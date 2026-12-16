#!/usr/bin/env python3
"""I2 manual terminal wizard — handoff-only convenience layer over I1 human intake.

The wizard helps a human reviewer fill a canonical workflow sheet one question at
a time in a manual terminal. It never captures, materializes, records validation,
presents attestation, seals, quarantines, publishes, or scores — those remain
manual ``scripts/human_intake.py`` operations. Wizard state and the draft sheet
are private regenerable scratch (mode 0600), never evidence: nothing here is
proof of humanity, independence, verdict truth, approval, correctness, adequacy,
or production acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment as ec  # noqa: E402
import human_intake as hi  # noqa: E402
import release_decision_sheet as release  # noqa: E402
import starlette_positive_control_adjudication as _starlette_adj  # noqa: E402
import werkzeug_positive_control_adjudication as _werkzeug_adj  # noqa: E402
import t7c2_blinded_packets as _t7  # noqa: E402
import track_a_adjudication as _ta  # noqa: E402

STATE_FORMAT = "mumei-demo-human-intake-wizard-state/v1"
WIZARD_FORMAT_VERSION = 1
STATE_FILENAME = "wizard-state.json"
DRAFT_FILENAME = "wizard-draft-sheet.json"
MAX_SHEET_BYTES = 1048576

WIZARD_BOUNDARY = (
    "wizard scratch only — not evidence, not attestation, not proof of humanity, independence, "
    "verdict truth, approval, correctness, adequacy, or production acceptance"
)

SCOPE_LOCAL_SHAPE = "local_shape_only_authoritative_validation_deferred"
SCOPE_EVIDENCE_ROOT = "authoritative_evidence_root_validation"
SCOPE_RELEASE = "release_decision_packet_validation"

SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
HEX32_RE = re.compile(r"^[0-9a-f]{32}$")
INT_RE = re.compile(r"^-?(0|[1-9][0-9]*)$")

BLINDING_SPOILER_KEYS = frozenset(
    {"expected_verdict", "answer_key", "machine_positive_rows", "producer_triage", "auto_provisional"}
)

# driver schema constants are imported, never redefined as literals — the schema
# registry scanner owns the single textual definition in each workflow module and
# this file must not drift the mechanical inventory
SCHEMA_T7 = _t7.SCHEMA_VERDICT_SHEET
SCHEMA_TRACK_A_BLINDED = _ta.SCHEMA_BLINDED_VERDICTS
SCHEMA_TRACK_A_UNBLINDED = _ta.SCHEMA_FINDING_ADJUDICATIONS
SCHEMA_STARLETTE = _starlette_adj.SCHEMA_ADJUDICATION
SCHEMA_WERKZEUG = _werkzeug_adj.SCHEMA_ADJUDICATION
SCHEMA_RELEASE = release.SHEET_SCHEMA

DRIVERS = {
    SCHEMA_RELEASE: {
        "workflow": hi.RELEASE_DECISION,
        "sheet_kind": hi.RELEASE_DECISION,
        "review_stage": "single-stage",
        "template_schema": SCHEMA_RELEASE,
        "question_plan_version": "release-decision-v1",
        "driver_id": hi.RELEASE_DECISION,
        "requires_prior_session": False,
        "requires_evidence_root": False,
    },
    SCHEMA_T7: {
        "workflow": "t7c2",
        "sheet_kind": "reviewer-verdicts",
        "review_stage": "single-stage",
        "template_schema": SCHEMA_T7,
        "question_plan_version": "t7c2-single-v1",
        "driver_id": "t7c2-reviewer-verdicts",
        "requires_prior_session": False,
        "requires_evidence_root": False,
    },
    SCHEMA_TRACK_A_BLINDED: {
        "workflow": "track-a",
        "sheet_kind": "blinded-verdicts",
        "review_stage": "blinded",
        "template_schema": SCHEMA_TRACK_A_BLINDED,
        "question_plan_version": "track-a-blinded-v1",
        "driver_id": "track-a-blinded-verdicts",
        "requires_prior_session": False,
        "requires_evidence_root": False,
    },
    SCHEMA_TRACK_A_UNBLINDED: {
        "workflow": "track-a",
        "sheet_kind": "finding-adjudications",
        "review_stage": "unblinded-adjudication",
        "template_schema": SCHEMA_TRACK_A_UNBLINDED,
        "question_plan_version": "track-a-unblinded-v1",
        "driver_id": "track-a-finding-adjudications",
        "requires_prior_session": True,
        "requires_evidence_root": False,
    },
    SCHEMA_STARLETTE: {
        "workflow": "starlette-positive-control",
        "sheet_kind": "positive-control-adjudication",
        "review_stage": "single-stage",
        "template_schema": SCHEMA_STARLETTE,
        "question_plan_version": "starlette-positive-control-v1",
        "driver_id": "starlette-positive-control-adjudication",
        "requires_prior_session": False,
        "requires_evidence_root": True,
    },
    SCHEMA_WERKZEUG: {
        "workflow": "werkzeug-positive-control",
        "sheet_kind": "positive-control-adjudication",
        "review_stage": "single-stage",
        "template_schema": SCHEMA_WERKZEUG,
        "question_plan_version": "werkzeug-positive-control-v1",
        "driver_id": "werkzeug-positive-control-adjudication",
        "requires_prior_session": False,
        "requires_evidence_root": True,
    },
}

# positive-control target modules share identical mechanics through
# positive_control_adjudication_common; only schema literals, cohort, evidence
# root and run ids differ per target. The wizard branches on this dispatch so
# no common validation logic is duplicated per target.
POSITIVE_CONTROL_MODULES = {
    SCHEMA_STARLETTE: _starlette_adj,
    SCHEMA_WERKZEUG: _werkzeug_adj,
}


def _positive_control_label(driver) -> str:
    # short target label for problem messages — 'starlette' / 'werkzeug'
    return driver["workflow"].split("-positive-control")[0]

T7_VERDICT_VALUES = ["approve_spec_change", "reject_spec_change", "fix_implementation", "needs_more_context"]
TRACK_A_CONFIDENCE_VALUES = ["certain", "uncertain"]
TRACK_A_ADJUDICATION_VALUES = ["confirmed_defect", "not_a_defect", "uncertain"]
TRACK_A_VISIBILITY_VALUES = ["machine_detected", "machine_missed", "out_of_scope", "uncertain"]
STARLETTE_DECISION_VALUES = [
    "pending",
    "positive_control_true_positive",
    "positive_control_candidate_refuted",
    "unrelated_true_defect",
    "false_positive",
]
STARLETTE_CANDIDATE_DECISIONS = frozenset({"positive_control_true_positive", "positive_control_candidate_refuted"})
STARLETTE_NON_CANDIDATE_DECISIONS = frozenset({"unrelated_true_defect", "false_positive"})

STATE_KEYS = (
    "state_format", "wizard_format_version", "question_plan_version", "intake_session_id",
    "challenge_sha256", "workflow", "sheet_kind", "review_stage", "reviewer_pseudonym",
    "cohort_binding_sha256", "template_sha256", "template_byte_count", "input_artifact_sha256s",
    "prior_session_provenance_sha256", "answers", "inactive_answers", "created_at_utc",
    "updated_at_utc", "draft_sha256", "draft_byte_count", "draft_generated_at_utc",
    "final_confirmation", "status", "boundary",
)

DECLARATION_QUESTION_IDS = frozenset(
    {"sheet.completion_declaration", "sheet.reviewer_is_independent_human", "sheet.not_packet_author_attestation"}
)
IDENTITY_QUESTION_IDS = frozenset({"sheet.reviewer_id", "sheet.adjudicator", "maintainer"})


def _utcnow() -> str:
    """Internal clock hook — tests monkeypatch this exact function object.
    Production CLI has no time override; timestamps are real current UTC."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now_dt():
    return datetime.now(timezone.utc)


# ---------- canonical encoding / digests ----------

def canonical_sheet_bytes(obj) -> bytes:
    """Canonical workflow sheet encoding: UTF-8 JSON, sorted keys, two-space
    indentation, one final LF. Deliberately distinct from the insertion-ordered
    I1 artifact encoding — different artifact families."""
    if isinstance(obj, dict) and obj.get("schema") == SCHEMA_RELEASE:
        return release.canonical_bytes(obj)
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_closed_strict_json(path):
    """Closure read + strict parse. Returns (raw_bytes, obj_or_None, problems)."""
    path = Path(path)
    problem = ec.read_source_problem(path)
    if problem is not None:
        return b"", None, [f"{path}: {problem}"]
    try:
        raw = ec.closed_read_bytes(path)
    except OSError as exc:
        return b"", None, [f"{path}: unreadable ({exc})"]
    try:
        obj = hi.strict_json_bytes(raw)
    except (ValueError, RecursionError) as exc:
        return raw, None, [f"{path}: strict JSON parse failure ({exc})"]
    return raw, obj, []


# ---------- driver selection and input coverage ----------

def select_driver(template_obj):
    if not isinstance(template_obj, dict):
        return None, ["template is not a JSON object"]
    schema = template_obj.get("schema")
    if not isinstance(schema, str):
        return None, ["template.schema missing or not a string — unsupported schema"]
    driver = DRIVERS.get(schema)
    if driver is None:
        return None, [f"unsupported template schema — no wizard driver exists for {schema!r}"]
    return driver, []


def _packet_ids_of(obj):
    rows = obj.get("packets") or obj.get("verdicts") or []
    ids = []
    for row in rows:
        if isinstance(row, dict) and isinstance(row.get("packet_id"), str):
            ids.append(row["packet_id"])
    return ids


def validate_input_coverage(driver, template_obj, input_objects, *, input_raws=()) -> list[str]:
    problems = []
    schema = driver["template_schema"]
    if schema == SCHEMA_RELEASE:
        if len(input_raws) != 1:
            return ["release decision requires exactly one release question packet"]
        try:
            draft = release.draft_sheet(input_raws[0])
            if release.canonical_bytes(template_obj) != release.canonical_bytes(draft):
                return ["release decision requires the exact blank draft for the supplied packet bytes"]
        except ValueError as exc:
            return [f"invalid release packet or blank draft: {exc}"]
        return []
    if schema in POSITIVE_CONTROL_MODULES:
        label = _positive_control_label(driver)
        target = POSITIVE_CONTROL_MODULES[schema]
        if len(input_objects) != 1:
            return [f"{label} driver requires exactly one adjudication packet input, got {len(input_objects)}"]
        packet = input_objects[0]
        if not isinstance(packet, dict):
            return [f"{label} adjudication packet is not an object"]
        if packet.get("schema") != target.SCHEMA_PACKET:
            problems.append(f"input packet schema mismatch for {label} positive control")
        packet_rows = {row.get("row_id"): row.get("fingerprint") for row in packet.get("rows", []) if isinstance(row, dict)}
        for index, row in enumerate(template_obj.get("rows", [])):
            if not isinstance(row, dict):
                problems.append(f"template row {index} is not an object")
                continue
            row_id = row.get("row_id")
            if row_id not in packet_rows:
                problems.append(f"template row {row_id!r} has no matching packet row")
            elif packet_rows[row_id] != row.get("fingerprint"):
                problems.append(f"template row {row_id!r} fingerprint does not match the packet row")
        template_ids = [row.get("row_id") for row in template_obj.get("rows", []) if isinstance(row, dict)]
        extra = sorted(set(packet_rows) - set(template_ids))
        if extra:
            problems.append(f"input packet rows not covered by the template: {extra}")
        return problems
    template_ids = _packet_ids_of(template_obj)
    input_ids = []
    for index, obj in enumerate(input_objects):
        if not isinstance(obj, dict):
            problems.append(f"input artifact {index} is not an object")
            continue
        packet_id = obj.get("packet_id")
        if not isinstance(packet_id, str) or not packet_id:
            problems.append(f"input artifact {index} lacks a packet_id string")
            continue
        input_ids.append(packet_id)
    if len(set(input_ids)) != len(input_ids):
        problems.append("duplicate input packet_id coverage")
    if sorted(input_ids) != sorted(template_ids):
        missing = sorted(set(template_ids) - set(input_ids))
        extra = sorted(set(input_ids) - set(template_ids))
        problems.append(f"input coverage mismatch — missing {missing} extra {extra}")
    return problems


def cohort_binding_object(driver, template_sha256: str, input_sha256s: list[str]) -> dict:
    return {
        "binding_format": "mumei-demo-human-intake-cohort-binding/v1",
        "input_artifact_sha256s": sorted(input_sha256s),
        "review_stage": driver["review_stage"],
        "sheet_kind": driver["sheet_kind"],
        "template_sha256": template_sha256,
        "workflow": driver["workflow"],
    }


def cohort_binding_digest(driver, template_sha256: str, input_sha256s: list[str]) -> str:
    return sha256_hex(canonical_sheet_bytes(cohort_binding_object(driver, template_sha256, input_sha256s)))


# ---------- challenge binding / track A guard ----------

def load_and_verify_challenge(session_dir, driver, binding_sha256: str):
    """Returns (challenge_obj, challenge_sha256, problems)."""
    problems = []
    challenge_path = Path(session_dir) / "challenge.json"
    raw, obj, load_problems = load_closed_strict_json(challenge_path)
    if load_problems:
        return None, None, load_problems
    validation = hi.validate_challenge(obj, now=_now_dt())
    if validation:
        return None, None, [f"challenge.json: {p}" for p in validation]
    if obj["privacy_class"] != "private":
        problems.append("challenge privacy_class must be private")
    if obj["cohort_binding_sha256"] != binding_sha256:
        problems.append("challenge cohort_binding_sha256 does not match the recomputed cohort binding digest")
    if obj["workflow"] != driver["workflow"]:
        problems.append(f"challenge workflow {obj['workflow']!r} does not match driver {driver['workflow']!r}")
    if obj["sheet_kind"] != driver["sheet_kind"]:
        problems.append(f"challenge sheet_kind {obj['sheet_kind']!r} does not match driver {driver['sheet_kind']!r}")
    if obj["review_stage"] != driver["review_stage"]:
        problems.append(f"challenge review_stage {obj['review_stage']!r} does not match driver {driver['review_stage']!r}")
    provenance_path = Path(session_dir) / "provenance.json"
    if os.path.lexists(provenance_path):
        problems.append(
            "terminal provenance already exists in the session — the wizard never participates in terminal-state interpretation"
        )
    if problems:
        return None, None, problems
    return obj, sha256_hex(raw), []


def verify_track_a_prior_stage(driver, challenge, template_obj, prior_session_dir) -> list[str]:
    problems = []
    if prior_session_dir is None:
        return ["track-a unblinded adjudication requires --prior-session-dir"]
    prior_dir = Path(prior_session_dir)
    prov_path = prior_dir / "provenance.json"
    prov_raw, prov_obj, prov_problems = load_closed_strict_json(prov_path)
    if prov_problems:
        return [f"prior provenance unreadable or invalid: {p}" for p in prov_problems]
    validation = hi.validate_provenance(prov_obj, now=_now_dt())
    if validation:
        return [f"prior provenance invalid: {p}" for p in validation]
    chal_path = prior_dir / "challenge.json"
    _chal_raw, chal_obj, chal_problems = load_closed_strict_json(chal_path)
    if chal_problems:
        return [f"prior challenge unreadable or invalid: {p}" for p in chal_problems]
    chal_validation = hi.validate_challenge(chal_obj, now=_now_dt())
    if chal_validation:
        return [f"prior challenge invalid: {p}" for p in chal_validation]
    if prov_obj["terminal_state"] != "sealed":
        problems.append("prior-stage provenance terminal_state is not sealed")
    if prov_obj["workflow"] != "track-a" or prov_obj["review_stage"] != "blinded" or prov_obj["sheet_kind"] != "blinded-verdicts":
        problems.append("prior-stage provenance is not a track-a blinded blinded-verdicts artifact")
    if chal_obj["reviewer_pseudonym"] != challenge["reviewer_pseudonym"]:
        problems.append("prior-stage reviewer pseudonym differs from the unblinded challenge reviewer")
    if sha256_hex(prov_raw) != challenge["prior_stage_provenance_sha256"]:
        problems.append("prior provenance bytes digest does not equal the challenge prior_stage_provenance_sha256")
    if prov_obj["canonical_sheet_sha256"] != template_obj.get("blinded_verdicts_sha256"):
        problems.append("prior provenance canonical_sheet_sha256 does not equal the template blinded_verdicts_sha256")
    return problems


# ---------- pristine template preflight ----------

def validate_pristine_template(driver, template_obj) -> list[str]:
    """Refuse machine-prefilled or human-prefilled mutable fields — the wizard
    cannot distinguish human prior work from machine prefill, so any filled
    mutable judgment/declaration field rejects start."""
    problems = []
    schema = driver["template_schema"]
    if not isinstance(template_obj, dict):
        return ["template is not an object"]
    if schema == SCHEMA_T7:
        if template_obj.get("reviewer_id") != "":
            problems.append("template reviewer_id is prefilled — pristine template required")
        if template_obj.get("reviewer_is_independent_human") is not False:
            problems.append("template reviewer_is_independent_human is prefilled")
        if template_obj.get("not_packet_author_attestation") is not False:
            problems.append("template not_packet_author_attestation is prefilled")
        for index, row in enumerate(template_obj.get("verdicts", []) if isinstance(template_obj.get("verdicts"), list) else []):
            if not isinstance(row, dict):
                problems.append(f"verdict row {index} is not an object")
                continue
            if row.get("verdict") != "" or row.get("duration_seconds") is not None or row.get("rationale") != "" or row.get("external_reference") is not None:
                problems.append(f"verdict row {index} has prefilled mutable fields")
    elif schema == SCHEMA_TRACK_A_BLINDED:
        if template_obj.get("reviewer_id") != "":
            problems.append("template reviewer_id is prefilled — pristine template required")
        if template_obj.get("completion_declaration") is not False:
            problems.append("template completion_declaration is prefilled")
        packets = template_obj.get("packets")
        if isinstance(packets, list):
            for index, row in enumerate(packets):
                if not isinstance(row, dict):
                    problems.append(f"packet row {index} is not an object")
                    continue
                if row.get("review_duration_seconds") is not None or row.get("defect_reports") != [] or row.get("notes") != "":
                    problems.append(f"packet row {index} has prefilled mutable fields")
    elif schema == SCHEMA_TRACK_A_UNBLINDED:
        if template_obj.get("completion_declaration") is not False:
            problems.append("template completion_declaration is prefilled")
        packets = template_obj.get("packets")
        if isinstance(packets, list):
            for index, packet in enumerate(packets):
                if not isinstance(packet, dict):
                    problems.append(f"packet row {index} is not an object")
                    continue
                for finding_index, finding in enumerate(packet.get("machine_findings", []) if isinstance(packet.get("machine_findings"), list) else []):
                    if isinstance(finding, dict) and (finding.get("adjudication") != "" or finding.get("rationale") != ""):
                        problems.append(f"packet {index} machine finding {finding_index} has prefilled adjudication fields")
                for defect_index, defect in enumerate(packet.get("blinded_defects", []) if isinstance(packet.get("blinded_defects"), list) else []):
                    if isinstance(defect, dict) and (
                        defect.get("machine_visibility") != "" or defect.get("machine_fingerprint") is not None or defect.get("rationale") != ""
                    ):
                        problems.append(f"packet {index} blinded defect {defect_index} has prefilled adjudication fields")
    elif schema in POSITIVE_CONTROL_MODULES:
        if template_obj.get("adjudicator") is not None or template_obj.get("adjudicated_at_utc") is not None or template_obj.get("conflict_of_interest") is not None:
            problems.append("template adjudicator/timestamp/conflict fields are prefilled")
        declarations = template_obj.get("independence_declarations")
        if isinstance(declarations, dict):
            for key, value in declarations.items():
                if value is not None:
                    problems.append(f"independence declaration {key} is prefilled")
        rows = template_obj.get("rows")
        if isinstance(rows, list):
            for index, row in enumerate(rows):
                if not isinstance(row, dict):
                    problems.append(f"row {index} is not an object")
                    continue
                if row.get("decision") != "pending" or row.get("rationale") != "" or row.get("source_lines") != []:
                    problems.append(f"row {index} has prefilled mutable fields")
    return problems


def blinding_spoiler_problems(obj, label) -> list[str]:
    """Structural key check over reviewer-visible blinded inputs — reject when
    spoiler keys occur anywhere in the object tree."""
    problems = []

    def walk(node, path):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in BLINDING_SPOILER_KEYS:
                    problems.append(f"{label}: spoiler key {key!r} present at {path}")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for index, item in enumerate(node):
                walk(item, f"{path}[{index}]")

    walk(obj, label)
    return problems


# ---------- packet context ----------

def build_packet_context(driver, input_objects, evidence_root=None, *, input_raws=()):
    """Mechanical row metadata for prompts/validation — never producer answer
    keys or expected verdicts."""
    problems = []
    context = {"rows": [], "packets": [], "line_counts": {}}
    schema = driver["template_schema"]
    if schema == SCHEMA_RELEASE:
        return {"release_packet": input_objects[0], "release_packet_raw": input_raws[0]}, []
    if schema in POSITIVE_CONTROL_MODULES:
        packet = input_objects[0] if input_objects else {}
        for row in packet.get("rows", []) if isinstance(packet, dict) else []:
            if not isinstance(row, dict):
                problems.append("packet row is not an object")
                continue
            context["rows"].append(
                {
                    "row_id": row.get("row_id"),
                    "run_id": row.get("run_id"),
                    "finding_index": row.get("finding_index"),
                    "fingerprint": row.get("fingerprint"),
                    "candidate_match": bool(row.get("candidate_match")),
                    "line": row.get("line"),
                    "category": row.get("category"),
                    "severity": row.get("severity"),
                    "message": row.get("message"),
                    "file_artifact_path": row.get("file_artifact_path"),
                }
            )
        for source in packet.get("source_files", []) if isinstance(packet, dict) else []:
            if isinstance(source, dict) and isinstance(source.get("text"), str) and isinstance(source.get("artifact_path"), str):
                context["line_counts"][source["artifact_path"]] = len(source["text"].splitlines())
        return context, problems
    for index, obj in enumerate(input_objects):
        if isinstance(obj, dict):
            context["packets"].append({"packet_id": obj.get("packet_id"), "input_index": index})
    return context, problems


# ---------- wizard state ----------

def initial_state(context) -> dict:
    now = _utcnow()
    return {
        "state_format": STATE_FORMAT,
        "wizard_format_version": WIZARD_FORMAT_VERSION,
        "question_plan_version": context["question_plan_version"],
        "intake_session_id": context["intake_session_id"],
        "challenge_sha256": context["challenge_sha256"],
        "workflow": context["workflow"],
        "sheet_kind": context["sheet_kind"],
        "review_stage": context["review_stage"],
        "reviewer_pseudonym": context["reviewer_pseudonym"],
        "cohort_binding_sha256": context["cohort_binding_sha256"],
        "template_sha256": context["template_sha256"],
        "template_byte_count": context["template_byte_count"],
        "input_artifact_sha256s": sorted(context["input_artifact_sha256s"]),
        "prior_session_provenance_sha256": context["prior_session_provenance_sha256"],
        "answers": {},
        "inactive_answers": {},
        "created_at_utc": now,
        "updated_at_utc": now,
        "draft_sha256": None,
        "draft_byte_count": None,
        "draft_generated_at_utc": None,
        "final_confirmation": None,
        "status": "in_progress",
        "boundary": WIZARD_BOUNDARY,
    }


def _answer_map_problems(value, label) -> list[str]:
    problems = []
    if not isinstance(value, dict):
        return [f"{label}: object required"]
    for question_id, entry in value.items():
        if not isinstance(question_id, str) or not question_id:
            problems.append(f"{label}: question ids must be non-empty strings")
            continue
        if not isinstance(entry, dict) or set(entry) != {"kind", "value"} or entry.get("kind") != "value":
            problems.append(f"{label}.{question_id}: exact {{'kind':'value','value':...}} shape required")
    return problems


def validate_state_object(state) -> list[str]:
    problems = []
    if not isinstance(state, dict):
        return ["wizard state is not an object"]
    keys = set(state)
    missing = set(STATE_KEYS) - keys
    extra = keys - set(STATE_KEYS)
    if missing:
        problems.append(f"wizard state missing keys {sorted(missing)}")
    if extra:
        problems.append(f"wizard state unknown keys {sorted(extra)}")
    if missing or extra:
        return problems
    if state["state_format"] != STATE_FORMAT:
        problems.append("wizard state format mismatch")
    if state["wizard_format_version"] != WIZARD_FORMAT_VERSION:
        problems.append("wizard format version unsupported — refusing to migrate in place")
    if state["question_plan_version"] not in {driver["question_plan_version"] for driver in DRIVERS.values()}:
        problems.append("question plan version unknown — refusing to reinterpret old answers")
    if not isinstance(state["intake_session_id"], str) or not HEX32_RE.match(state["intake_session_id"]):
        problems.append("intake_session_id lowercase 32-hex required")
    for key in ("challenge_sha256", "cohort_binding_sha256", "template_sha256"):
        if not isinstance(state[key], str) or not SHA256_RE.match(state[key]):
            problems.append(f"{key} lowercase 64-hex required")
    if not isinstance(state["template_byte_count"], int) or isinstance(state["template_byte_count"], bool) or state["template_byte_count"] < 1:
        problems.append("template_byte_count positive integer required")
    inputs = state["input_artifact_sha256s"]
    if (
        not isinstance(inputs, list)
        or not inputs
        or any(not isinstance(item, str) or not SHA256_RE.match(item) for item in inputs)
        or inputs != sorted(inputs)
        or len(set(inputs)) != len(inputs)
    ):
        problems.append("input_artifact_sha256s must be a sorted list of unique lowercase sha256 strings")
    prior = state["prior_session_provenance_sha256"]
    if prior is not None and (not isinstance(prior, str) or not SHA256_RE.match(prior)):
        problems.append("prior_session_provenance_sha256 must be sha256 or null")
    problems.extend(_answer_map_problems(state["answers"], "answers"))
    problems.extend(_answer_map_problems(state["inactive_answers"], "inactive_answers"))
    overlap = set(state["answers"]) & set(state["inactive_answers"])
    if overlap:
        problems.append(f"question ids in both answers and inactive_answers: {sorted(overlap)}")
    for key in ("created_at_utc", "updated_at_utc"):
        if hi.parse_strict_timestamp(state[key]) is None:
            problems.append(f"{key} strict UTC timestamp required")
    draft_sha = state["draft_sha256"]
    if draft_sha is None:
        if state["draft_byte_count"] is not None or state["draft_generated_at_utc"] is not None:
            problems.append("draft metadata inconsistent — sha256 null but byte count/timestamp present")
    else:
        if not isinstance(draft_sha, str) or not SHA256_RE.match(draft_sha):
            problems.append("draft_sha256 lowercase 64-hex required")
        if not isinstance(state["draft_byte_count"], int) or isinstance(state["draft_byte_count"], bool) or state["draft_byte_count"] < 1:
            problems.append("draft_byte_count positive integer required when draft present")
        if hi.parse_strict_timestamp(state["draft_generated_at_utc"]) is None:
            problems.append("draft_generated_at_utc strict UTC timestamp required when draft present")
    confirmation = state["final_confirmation"]
    if confirmation is not None:
        if not isinstance(confirmation, dict) or set(confirmation) != {"sheet_sha256", "confirmed_at_utc"}:
            problems.append("final_confirmation exact shape required")
        else:
            if not isinstance(confirmation["sheet_sha256"], str) or not SHA256_RE.match(confirmation["sheet_sha256"]):
                problems.append("final_confirmation.sheet_sha256 lowercase 64-hex required")
            if hi.parse_strict_timestamp(confirmation["confirmed_at_utc"]) is None:
                problems.append("final_confirmation.confirmed_at_utc strict UTC timestamp required")
    if state["status"] not in ("in_progress", "ready_to_finish", "draft_generated", "final_confirmed"):
        problems.append("status enum violation")
    if state["boundary"] != WIZARD_BOUNDARY:
        problems.append("boundary exact string mismatch")
    if hi.pseudonym_problem(state["reviewer_pseudonym"]):
        problems.append(f"reviewer_pseudonym: {hi.pseudonym_problem(state['reviewer_pseudonym'])}")
    return problems


def load_wizard_state(session_dir):
    """Load + validate wizard state. Returns (state_or_None, problems)."""
    path = Path(session_dir) / STATE_FILENAME
    raw, obj, problems = load_closed_strict_json(path)
    if problems:
        return None, problems
    validation = validate_state_object(obj)
    if validation:
        return None, [f"wizard-state.json: {p}" for p in validation]
    return obj, []


def write_wizard_state(session_dir, state) -> None:
    """Atomic private scratch replace — mode 0600, symlink target/parents refused."""
    state["updated_at_utc"] = _utcnow()
    ec.atomic_replace_bytes(Path(session_dir) / STATE_FILENAME, hi.canonical_bytes(state), private=True)


# ---------- question engine ----------

def _question(question_id, input_kind, prompt, control_only, enum_values, target_path, depends_on, row_key):
    return {
        "question_id": question_id,
        "input_kind": input_kind,
        "prompt": prompt,
        "control_only": control_only,
        "enum_values": enum_values,
        "target_path": target_path,
        "depends_on": depends_on,
        "row_key": row_key,
    }


def _answered(answers, question_id):
    entry = answers.get(question_id)
    if isinstance(entry, dict) and entry.get("kind") == "value":
        return True, entry.get("value")
    return False, None


def _release_deferral_blocks_go(packet, prerequisite_id):
    if packet.get("release") == release.CURRENT_RELEASE:
        return prerequisite_id not in {item[0] for item in release.REQUIRED_V076}
    return True


def _has_blocking_release_deferral(packet, answers):
    return any(
        _answered(answers, f"{row['id']}.decision")[1] == "defer"
        and _release_deferral_blocks_go(packet, row["id"])
        for row in packet["prerequisites"]
    )


def _iter_plan_items(driver, template_obj, packet_context, answers):
    """Yield the positional argument tuples of every active-plan question in
    exact plan order — the single structural source for both full plan
    materialization and lazy runtime scans. No question dict is constructed
    here, so scanning never materializes the plan: memory stays constant even
    for a huge declared defect count."""
    schema = driver["template_schema"]
    pseudonym_note = "must exactly equal the challenge reviewer pseudonym"
    if schema == SCHEMA_RELEASE:
        packet = packet_context["release_packet"]
        yield (
            "maintainer", "release_text", f"{packet['questions'][0]['prompt']} It {pseudonym_note}.",
            False, None, ("maintainer",), [], None,
        )
        for question in packet["questions"][1:]:
            ident = question["id"]
            path = ("overall",) if ident == "overall" else ("prerequisites", ident)
            label = question["prompt"].removesuffix(" Give a reason.")
            choices = question["choices"]
            if ident == "overall" and _has_blocking_release_deferral(packet, answers):
                choices = ["defer"]
                label = "Record the overall decision: only defer is available while a blocking prerequisite is deferred."
            yield (
                f"{ident}.decision", "enum", label, False, choices,
                (*path, "decision"), [], ident,
            )
            yield (
                f"{ident}.reason", "release_text", f"Give your reason for {ident}.",
                False, None, (*path, "reason"), [], ident,
            )
    elif schema == SCHEMA_T7:
        yield (
            "sheet.reviewer_id", "nonempty_string",
            f"Reviewer pseudonym ({pseudonym_note}).", False, None, ("reviewer_id",), [], None,
        )
        for index, row in enumerate(template_obj.get("verdicts", [])):
            packet_id = row.get("packet_id") if isinstance(row, dict) else None
            prefix = f"verdicts.{index}"
            row_key = packet_id
            action_qid = f"{prefix}.#row_action"
            yield (
                action_qid, "enum",
                f"Row {index} (packet {packet_id}): answer this row or leave it blank?", True,
                ["answer_row", "leave_blank"], None, [], row_key,
            )
            answered, action = _answered(answers, action_qid)
            if answered and action == "answer_row":
                yield (
                    f"{prefix}.verdict", "enum",
                    f"Row {index} (packet {packet_id}): verdict.", False,
                    list(T7_VERDICT_VALUES), ("verdicts", index, "verdict"), [action_qid], row_key,
                )
                yield (
                    f"{prefix}.duration_seconds", "number",
                    f"Row {index} (packet {packet_id}): review duration in seconds (finite, >= 0).", False,
                    None, ("verdicts", index, "duration_seconds"), [action_qid], row_key,
                )
                yield (
                    f"{prefix}.rationale", "nonempty_string",
                    f"Row {index} (packet {packet_id}): rationale.", False,
                    None, ("verdicts", index, "rationale"), [action_qid], row_key,
                )
                ext_qid = f"{prefix}.#external_reference_present"
                yield (
                    ext_qid, "boolean",
                    f"Row {index} (packet {packet_id}): is there an external reference?", True,
                    None, None, [action_qid], row_key,
                )
                ext_answered, ext_present = _answered(answers, ext_qid)
                if ext_answered and ext_present is True:
                    yield (
                        f"{prefix}.external_reference", "nonempty_string",
                        f"Row {index} (packet {packet_id}): external reference.", False,
                        None, ("verdicts", index, "external_reference"), [action_qid, ext_qid], row_key,
                    )
        yield (
            "sheet.reviewer_is_independent_human", "boolean",
            "Declaration: you are an independent human reviewer (exact true/false).", False,
            None, ("reviewer_is_independent_human",), [], None,
        )
        yield (
            "sheet.not_packet_author_attestation", "boolean",
            "Declaration: you are not the packet author (exact true/false).", False,
            None, ("not_packet_author_attestation",), [], None,
        )
    elif schema == SCHEMA_TRACK_A_BLINDED:
        yield (
            "sheet.reviewer_id", "nonempty_string",
            f"Reviewer pseudonym ({pseudonym_note}).", False, None, ("reviewer_id",), [], None,
        )
        for index, row in enumerate(template_obj.get("packets", [])):
            packet_id = row.get("packet_id") if isinstance(row, dict) else None
            prefix = f"packets.{index}"
            yield (
                f"{prefix}.review_duration_seconds", "number",
                f"Packet {index} ({packet_id}): review duration in seconds (finite, > 0).", False,
                None, ("packets", index, "review_duration_seconds"), [], packet_id,
            )
            yield (
                f"{prefix}.notes", "string",
                f"Packet {index} ({packet_id}): notes (empty allowed).", False,
                None, ("packets", index, "notes"), [], packet_id,
            )
            count_qid = f"{prefix}.#defect_count"
            yield (
                count_qid, "integer",
                f"Packet {index} ({packet_id}): number of defect reports (integer >= 0).", True,
                None, None, [], packet_id,
            )
            count_answered, count = _answered(answers, count_qid)
            if count_answered and isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                for defect_index in range(count):
                    dprefix = f"{prefix}.defect_reports.{defect_index}"
                    dep = [count_qid]
                    yield (
                        f"{dprefix}.defect_id", "nonempty_string",
                        f"Packet {index} defect {defect_index}: defect identifier.", False,
                        None, ("packets", index, "defect_reports", defect_index, "defect_id"), dep, packet_id,
                    )
                    yield (
                        f"{dprefix}.description", "nonempty_string",
                        f"Packet {index} defect {defect_index}: description.", False,
                        None, ("packets", index, "defect_reports", defect_index, "description"), dep, packet_id,
                    )
                    yield (
                        f"{dprefix}.in_scope", "boolean",
                        f"Packet {index} defect {defect_index}: in scope (exact true/false)?", False,
                        None, ("packets", index, "defect_reports", defect_index, "in_scope"), dep, packet_id,
                    )
                    yield (
                        f"{dprefix}.confidence", "enum",
                        f"Packet {index} defect {defect_index}: confidence.", False,
                        list(TRACK_A_CONFIDENCE_VALUES), ("packets", index, "defect_reports", defect_index, "confidence"), dep, packet_id,
                    )
                    for opt_key, opt_kind, opt_desc in (
                        ("function", "nonempty_string", "function name (non-empty string)"),
                        ("line_start", "integer", "start line (integer > 0)"),
                        ("line_end", "integer", "end line (integer > 0)"),
                        ("severity", "nonempty_string", "severity (non-empty string)"),
                    ):
                        has_qid = f"{dprefix}.#has_{opt_key}"
                        yield (
                            has_qid, "boolean",
                            f"Packet {index} defect {defect_index}: record {opt_key}?", True,
                            None, None, dep, packet_id,
                        )
                        has_answered, has_value = _answered(answers, has_qid)
                        if has_answered and has_value is True:
                            yield (
                                f"{dprefix}.{opt_key}", opt_kind,
                                f"Packet {index} defect {defect_index}: {opt_desc}.", False,
                                None, ("packets", index, "defect_reports", defect_index, opt_key), dep + [has_qid], packet_id,
                            )
        yield (
            "sheet.completion_declaration", "boolean",
            "Declaration: the blinded review is complete (exact true/false).", False,
            None, ("completion_declaration",), [], None,
        )
    elif schema == SCHEMA_TRACK_A_UNBLINDED:
        for index, packet in enumerate(template_obj.get("packets", [])):
            packet_id = packet.get("packet_id") if isinstance(packet, dict) else None
            prefix = f"packets.{index}"
            findings = packet.get("machine_findings", []) if isinstance(packet, dict) else []
            for finding_index, finding in enumerate(findings):
                message = finding.get("message") if isinstance(finding, dict) else None
                fprefix = f"{prefix}.machine_findings.{finding_index}"
                yield (
                    f"{fprefix}.adjudication", "enum",
                    f"Packet {index} ({packet_id}) machine finding {finding_index} ({message}): adjudication.", False,
                    list(TRACK_A_ADJUDICATION_VALUES), ("packets", index, "machine_findings", finding_index, "adjudication"), [], packet_id,
                )
                yield (
                    f"{fprefix}.rationale", "nonempty_string",
                    f"Packet {index} ({packet_id}) machine finding {finding_index}: rationale.", False,
                    None, ("packets", index, "machine_findings", finding_index, "rationale"), [], packet_id,
                )
            defects = packet.get("blinded_defects", []) if isinstance(packet, dict) else []
            for defect_index, defect in enumerate(defects):
                defect_id = defect.get("defect_id") if isinstance(defect, dict) else None
                dprefix = f"{prefix}.blinded_defects.{defect_index}"
                vis_qid = f"{dprefix}.machine_visibility"
                yield (
                    vis_qid, "enum",
                    f"Packet {index} ({packet_id}) blinded defect {defect_index} ({defect_id}): machine visibility.", False,
                    list(TRACK_A_VISIBILITY_VALUES), ("packets", index, "blinded_defects", defect_index, "machine_visibility"), [], packet_id,
                )
                vis_answered, visibility = _answered(answers, vis_qid)
                if vis_answered and visibility == "machine_detected":
                    yield (
                        f"{dprefix}.machine_fingerprint", "sha256",
                        f"Packet {index} ({packet_id}) blinded defect {defect_index}: machine finding fingerprint (64 lowercase hex).", False,
                        None, ("packets", index, "blinded_defects", defect_index, "machine_fingerprint"), [vis_qid], packet_id,
                    )
                yield (
                    f"{dprefix}.rationale", "nonempty_string",
                    f"Packet {index} ({packet_id}) blinded defect {defect_index}: rationale.", False,
                    None, ("packets", index, "blinded_defects", defect_index, "rationale"), [], packet_id,
                )
        yield (
            "sheet.completion_declaration", "boolean",
            "Declaration: the adjudication is complete (exact true/false).", False,
            None, ("completion_declaration",), [], None,
        )
    elif schema in POSITIVE_CONTROL_MODULES:
        rows = template_obj.get("rows", [])
        packet_rows = {row["row_id"]: row for row in packet_context.get("rows", [])}
        for index, row in enumerate(rows):
            row_id = row.get("row_id") if isinstance(row, dict) else None
            meta = packet_rows.get(row_id, {})
            prefix = f"rows.{index}"
            context_note = f"row {row_id} (candidate_match={meta.get('candidate_match')}, line={meta.get('line')})"
            yield (
                f"{prefix}.decision", "enum",
                f"Row {index} {context_note}: decision.", False,
                list(STARLETTE_DECISION_VALUES), ("rows", index, "decision"), [], row_id,
            )
            yield (
                f"{prefix}.rationale", "string",
                f"Row {index} {context_note}: rationale (empty allowed only when decision is pending).", False,
                None, ("rows", index, "rationale"), [], row_id,
            )
            yield (
                f"{prefix}.source_lines", "integer_list",
                f"Row {index} {context_note}: pinned source line references (JSON array of positive integers).", False,
                None, ("rows", index, "source_lines"), [], row_id,
            )
        # adjudicator/conflict/declaration questions exist only when at least
        # one row decision is non-pending — an all-pending sheet keeps null
        # adjudicator/timestamp/declarations and never asks them
        any_nonpending = False
        for index in range(len(rows)):
            answered, decision = _answered(answers, f"rows.{index}.decision")
            if answered and decision != "pending":
                any_nonpending = True
                break
        if any_nonpending:
            yield (
                "sheet.adjudicator", "nonempty_string",
                f"Adjudicator pseudonym ({pseudonym_note}).", False, None, ("adjudicator",), [], None,
            )
            coi_qid = "sheet.#has_conflict_of_interest"
            yield (
                coi_qid, "boolean",
                "Do you have a conflict of interest to declare (exact true/false)?", True, None, None, [], None,
            )
            coi_answered, has_coi = _answered(answers, coi_qid)
            if coi_answered and has_coi is True:
                yield (
                    "sheet.conflict_of_interest", "string",
                    "Conflict of interest declaration (string, empty allowed).", False,
                    None, ("conflict_of_interest",), [coi_qid], None,
                )
            for key in ("not_machine_output_producer", "not_target_selector", "not_audit_implementation_author"):
                yield (
                    f"sheet.independence_declarations.{key}", "boolean",
                    f"Independence declaration {key} (exact true/false).", False,
                    None, ("independence_declarations", key), [], None,
                )



def active_question_plan(driver, template_obj, packet_context, answers) -> list[dict]:
    """Recompute the active question list deterministically from the pristine
    template row order, exact driver rules, and structural answers in active
    state. Never sorted or reordered.

    Exact helper semantics are unchanged — this materializes the full list.
    Wizard runtime paths never call this for scan/lookup; they use the lazy
    item scans below so a huge declared defect count cannot force the whole
    plan into memory."""
    return [_question(*item) for item in _iter_plan_items(driver, template_obj, packet_context, answers)]


def _first_unanswered_lazy(driver, template_obj, packet_context, answers):
    """First unanswered active question, or None. Constant memory even when
    the declared defect count expands the plan to millions of items: the
    blinded driver uses the analytic fast scan, every other driver scans plan
    items lazily (their plan size is bounded by the pristine template)."""
    if driver["template_schema"] == SCHEMA_TRACK_A_BLINDED:
        qid = _blinded_first_unanswered_qid(template_obj, answers)
        if qid is None:
            return None
        return _blinded_construct_question(template_obj, answers, qid)
    for item in _iter_plan_items(driver, template_obj, packet_context, answers):
        answered, _value = _answered(answers, item[0])
        if not answered:
            return _question(*item)
    return None


def _find_active_question_lazy(driver, template_obj, packet_context, answers, question_id):
    """The active question dict for question_id, or None when it is not part
    of the recomputed active plan. Never materializes the plan; the blinded
    driver resolves membership analytically in constant time so a deep
    question id cannot force a linear scan."""
    if driver["template_schema"] == SCHEMA_TRACK_A_BLINDED:
        return _blinded_construct_question(template_obj, answers, question_id)
    for item in _iter_plan_items(driver, template_obj, packet_context, answers):
        if item[0] == question_id:
            return _question(*item)
    return None


def _plan_question_count(driver, template_obj, packet_context, answers) -> int:
    """Exact active-plan length without materializing any question dict."""
    return sum(1 for _ in _iter_plan_items(driver, template_obj, packet_context, answers))


# ---------- blinded-driver analytic fast scan ----------
#
# The track-a blinded plan is the only driver whose question count is
# controlled by reviewer input (`#defect_count`), so it is the only driver
# that can be inflated into millions of questions. The scans below walk the
# exact same question ordering analytically — per-coordinate key lookups,
# constant memory, no plan-item tuples constructed for fully answered defect
# blocks — instead of iterating the item generator linearly. The ordering
# skeleton constants are shared with the generator, and randomized
# equivalence tests pin byte-identical behavior against the exact materialized
# plan oracle. Only the blinded driver needs this; every other driver's plan
# size is bounded by the pristine template itself.

# (field, input_kind, prompt fragment) — exact ordering of the required
# per-defect questions, shared with the generator block below
_BLINDED_DEFECT_REQUIRED = (
    ("defect_id", "nonempty_string", "defect identifier."),
    ("description", "nonempty_string", "description."),
    ("in_scope", "boolean", "in scope (exact true/false)?"),
    ("confidence", "enum", "confidence."),
)

# (field, input_kind, description fragment) — exact ordering of the optional
# per-defect control/value question pairs, shared with the generator block
_BLINDED_DEFECT_OPTIONAL = (
    ("function", "nonempty_string", "function name (non-empty string)"),
    ("line_start", "integer", "start line (integer > 0)"),
    ("line_end", "integer", "end line (integer > 0)"),
    ("severity", "nonempty_string", "severity (non-empty string)"),
)


def _blinded_valid_count(answers, count_qid):
    answered, count = _answered(answers, count_qid)
    if answered and isinstance(count, int) and not isinstance(count, bool) and count >= 0:
        return count
    return None


def _blinded_defect_active_qids(answers, dprefix):
    """Active question ids of one blinded defect block in exact plan order,
    expanding optional-value questions under the same control-answer rule as
    the plan generator."""
    for field, _kind, _frag in _BLINDED_DEFECT_REQUIRED:
        yield f"{dprefix}.{field}"
    for opt, _kind, _desc in _BLINDED_DEFECT_OPTIONAL:
        has_qid = f"{dprefix}.#has_{opt}"
        yield has_qid
        answered, value = _answered(answers, has_qid)
        if answered and value is True:
            yield f"{dprefix}.{opt}"


def _blinded_first_unanswered_qid(template_obj, answers):
    """First unanswered active question id in exact plan order, or None.
    Analytic fast scan — constant memory, per-defect direct key lookups.
    The defect-block inner loop is deliberately inlined (no per-item generator
    or helper calls): question ordering is driven by the shared
    _BLINDED_DEFECT_REQUIRED/_BLINDED_DEFECT_OPTIONAL constants and randomized
    equivalence tests pin exact agreement with the materialized plan oracle."""
    get = answers.get

    def unanswered(qid):
        entry = get(qid)
        return not (isinstance(entry, dict) and entry.get("kind") == "value")

    if unanswered("sheet.reviewer_id"):
        return "sheet.reviewer_id"
    req_suffixes = tuple("." + field for field, _kind, _frag in _BLINDED_DEFECT_REQUIRED)
    opt_pairs = tuple(
        (".#has_" + opt, "." + opt) for opt, _kind, _desc in _BLINDED_DEFECT_OPTIONAL
    )
    for index, row in enumerate(template_obj.get("packets", [])):
        prefix = f"packets.{index}"
        for suffix in ("review_duration_seconds", "notes", "#defect_count"):
            qid = f"{prefix}.{suffix}"
            if unanswered(qid):
                return qid
        count = _blinded_valid_count(answers, f"{prefix}.#defect_count")
        if count is not None:
            defect_base = f"{prefix}.defect_reports."
            for defect_index in range(count):
                dprefix = f"{defect_base}{defect_index}"
                first = None
                for suffix in req_suffixes:
                    qid = dprefix + suffix
                    entry = get(qid)
                    if not (isinstance(entry, dict) and entry.get("kind") == "value"):
                        first = qid
                        break
                if first is None:
                    for has_suffix, value_suffix in opt_pairs:
                        has_qid = dprefix + has_suffix
                        entry = get(has_qid)
                        if not (isinstance(entry, dict) and entry.get("kind") == "value"):
                            first = has_qid
                            break
                        if entry.get("value") is True:
                            value_qid = dprefix + value_suffix
                            entry = get(value_qid)
                            if not (isinstance(entry, dict) and entry.get("kind") == "value"):
                                first = value_qid
                                break
                if first is not None:
                    return first
    if unanswered("sheet.completion_declaration"):
        return "sheet.completion_declaration"
    return None


def _blinded_iter_active_qids(template_obj, answers):
    """Every active question id in exact plan order — used for status output,
    whose size is inherently linear in the plan size."""
    yield "sheet.reviewer_id"
    for index, row in enumerate(template_obj.get("packets", [])):
        prefix = f"packets.{index}"
        yield f"{prefix}.review_duration_seconds"
        yield f"{prefix}.notes"
        count_qid = f"{prefix}.#defect_count"
        yield count_qid
        count = _blinded_valid_count(answers, count_qid)
        if count is not None:
            for defect_index in range(count):
                yield from _blinded_defect_active_qids(answers, f"{prefix}.defect_reports.{defect_index}")
    yield "sheet.completion_declaration"


def _canonical_int_segment(segment):
    """int value of a canonical decimal index segment, or None when the
    segment is not exactly the canonical ASCII rendering — unicode digits,
    leading zeros, signs and empty segments are never question coordinates."""
    if not segment or not segment.isascii() or not segment.isdigit():
        return None
    try:
        value = int(segment)
    except ValueError:
        return None
    if str(value) != segment:
        return None
    return value


def _blinded_construct_question(template_obj, answers, question_id):
    """The active question dict for question_id in the blinded driver, or
    None when it is not part of the recomputed active plan. Coordinate-based
    analytic construction — constant time independent of defect count, so a
    deep question id never triggers a linear plan scan. Mirrors the generator
    item-for-item; randomized equivalence tests pin exact agreement."""
    pseudonym_note = "must exactly equal the challenge reviewer pseudonym"
    if question_id == "sheet.reviewer_id":
        return _question(
            "sheet.reviewer_id", "nonempty_string",
            f"Reviewer pseudonym ({pseudonym_note}).", False, None, ("reviewer_id",), [], None,
        )
    if question_id == "sheet.completion_declaration":
        return _question(
            "sheet.completion_declaration", "boolean",
            "Declaration: the blinded review is complete (exact true/false).", False,
            None, ("completion_declaration",), [], None,
        )
    parts = question_id.split(".")
    if len(parts) < 3 or parts[0] != "packets":
        return None
    index = _canonical_int_segment(parts[1])
    if index is None:
        return None
    packets = template_obj.get("packets", [])
    if index >= len(packets):
        return None
    row = packets[index]
    packet_id = row.get("packet_id") if isinstance(row, dict) else None
    prefix = f"packets.{index}"
    if len(parts) == 3:
        suffix = parts[2]
        if suffix == "review_duration_seconds":
            return _question(
                f"{prefix}.review_duration_seconds", "number",
                f"Packet {index} ({packet_id}): review duration in seconds (finite, > 0).", False,
                None, ("packets", index, "review_duration_seconds"), [], packet_id,
            )
        if suffix == "notes":
            return _question(
                f"{prefix}.notes", "string",
                f"Packet {index} ({packet_id}): notes (empty allowed).", False,
                None, ("packets", index, "notes"), [], packet_id,
            )
        if suffix == "#defect_count":
            return _question(
                f"{prefix}.#defect_count", "integer",
                f"Packet {index} ({packet_id}): number of defect reports (integer >= 0).", True,
                None, None, [], packet_id,
            )
        return None
    if len(parts) != 5 or parts[2] != "defect_reports":
        return None
    defect_index = _canonical_int_segment(parts[3])
    if defect_index is None:
        return None
    count_qid = f"{prefix}.#defect_count"
    count = _blinded_valid_count(answers, count_qid)
    if count is None or defect_index >= count:
        return None
    field = parts[4]
    dprefix = f"{prefix}.defect_reports.{defect_index}"
    dep = [count_qid]
    for req_field, kind, frag in _BLINDED_DEFECT_REQUIRED:
        if field == req_field:
            enum_values = list(TRACK_A_CONFIDENCE_VALUES) if req_field == "confidence" else None
            return _question(
                f"{dprefix}.{req_field}", kind,
                f"Packet {index} defect {defect_index}: {frag}", False,
                enum_values, ("packets", index, "defect_reports", defect_index, req_field), dep, packet_id,
            )
    if field.startswith("#has_"):
        opt = field[len("#has_"):]
        for opt_key, _kind, _desc in _BLINDED_DEFECT_OPTIONAL:
            if opt == opt_key:
                return _question(
                    f"{dprefix}.#has_{opt_key}", "boolean",
                    f"Packet {index} defect {defect_index}: record {opt_key}?", True,
                    None, None, dep, packet_id,
                )
        return None
    for opt_key, opt_kind, opt_desc in _BLINDED_DEFECT_OPTIONAL:
        if field == opt_key:
            has_qid = f"{dprefix}.#has_{opt_key}"
            answered, has_value = _answered(answers, has_qid)
            if not (answered and has_value is True):
                # the optional value question is not active unless its control
                # answer is exactly true — never silently reactivated
                return None
            return _question(
                f"{dprefix}.{opt_key}", opt_kind,
                f"Packet {index} defect {defect_index}: {opt_desc}.", False,
                None, ("packets", index, "defect_reports", defect_index, opt_key), dep + [has_qid], packet_id,
            )
    return None


def _plan_answered_unanswered_ids(driver, template_obj, packet_context, answers):
    """(answered_ids, unanswered_ids) in exact plan order, scanning items
    without constructing question dicts. Output size is inherently linear in
    the plan size; memory beyond the output itself stays constant."""
    answered_ids = []
    unanswered_ids = []
    if driver["template_schema"] == SCHEMA_TRACK_A_BLINDED:
        qid_iter = _blinded_iter_active_qids(template_obj, answers)
    else:
        qid_iter = (item[0] for item in _iter_plan_items(driver, template_obj, packet_context, answers))
    for qid in qid_iter:
        if qid in answers:
            answered_ids.append(qid)
        else:
            unanswered_ids.append(qid)
    return answered_ids, unanswered_ids


def first_unanswered_question(plan, answers):
    for question in plan:
        answered, _value = _answered(answers, question["question_id"])
        if not answered:
            return question
    return None


# ---------- typed input parsing ----------

def parse_answer_value(question, literal: str):
    """Exact lexical parsing — invalid input rejected before state mutation.
    Returns (value_or_None, problem_or_None). Never trims, never coerces,
    never picks the nearest enum."""
    if not isinstance(literal, str):
        return None, "literal input must be a string"
    kind = question["input_kind"]
    if kind == "release_text":
        try:
            return release.validate_text(literal, "answer"), None
        except release.Invalid as exc:
            return None, str(exc)
    if kind == "string":
        return literal, None
    if kind == "nonempty_string":
        if len(literal) == 0:
            return None, "empty input rejected — a non-empty string is required"
        return literal, None
    if kind == "boolean":
        if literal == "true":
            return True, None
        if literal == "false":
            return False, None
        return None, "invalid boolean — exact 'true' or 'false' lowercase required"
    if kind == "enum":
        if literal in (question.get("enum_values") or []):
            return literal, None
        return None, "invalid enum value — exact case-sensitive token required"
    if kind == "sha256":
        if SHA256_RE.match(literal):
            return literal, None
        return None, "invalid sha256 — exact 64 lowercase hex characters required"
    if kind == "number":
        if literal != literal.strip() or literal == "":
            return None, "invalid number — no leading/trailing whitespace allowed"
        try:
            value = hi.strict_json_loads(literal)
        except ValueError:
            return None, "invalid number — one strict JSON numeric literal required"
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None, "invalid number — one strict JSON numeric literal required"
        if isinstance(value, float) and not math.isfinite(value):
            return None, "invalid number — non-finite or overflowing literal rejected"
        return value, None
    if kind == "integer":
        if literal != literal.strip() or not INT_RE.match(literal):
            return None, "invalid integer — one strict JSON integer literal without decimal point or exponent required"
        try:
            return int(literal), None
        except ValueError:
            return None, "invalid integer literal"
    if kind == "integer_list":
        if literal != literal.strip() or literal == "":
            return None, "invalid integer list — no leading/trailing whitespace allowed"
        try:
            value = hi.strict_json_loads(literal)
        except ValueError:
            return None, "invalid integer list — one strict JSON array required"
        if not isinstance(value, list):
            return None, "invalid integer list — a JSON array is required"
        for item in value:
            if isinstance(item, bool) or not isinstance(item, int) or item < 1:
                return None, "invalid integer list — every element must be a positive integer"
        return value, None
    return None, f"unknown input kind {kind!r}"


def _range_problems(question, value) -> list[str]:
    """Field range checks applied after lexical parsing — never clamped."""
    problems = []
    qid = question["question_id"]
    kind = question["input_kind"]
    if kind == "number" and isinstance(value, (int, float)) and not isinstance(value, bool):
        if qid.endswith(".review_duration_seconds"):
            if value <= 0:
                problems.append("review duration must be > 0")
        elif qid.endswith(".duration_seconds"):
            if value < 0:
                problems.append("duration must be >= 0")
    if kind == "integer" and isinstance(value, int) and not isinstance(value, bool):
        if qid.endswith("#defect_count"):
            if value < 0:
                problems.append("defect count must be >= 0")
        elif qid.endswith("line_start") or qid.endswith("line_end"):
            if value <= 0:
                problems.append("line number must be > 0")
    return problems


# ---------- answer recording / invalidation ----------

def _is_declaration_question(question_id) -> bool:
    return question_id in DECLARATION_QUESTION_IDS or question_id.startswith("sheet.independence_declarations.")


def _is_identity_question(question_id) -> bool:
    return question_id in IDENTITY_QUESTION_IDS


def _clear_draft_and_confirmation(state) -> None:
    state["draft_sha256"] = None
    state["draft_byte_count"] = None
    state["draft_generated_at_utc"] = None
    state["final_confirmation"] = None


def record_answer(state, question_id: str, value, packet_context=None) -> None:
    """Record one validated answer. Re-entering the exact same JSON value is
    not a change and invalidates nothing."""
    previous = state["answers"].get(question_id)
    old_value = previous.get("value") if isinstance(previous, dict) else None
    had_value = isinstance(previous, dict)
    state["answers"][question_id] = {"kind": "value", "value": value}
    state["inactive_answers"].pop(question_id, None)
    if had_value and old_value == value:
        # re-entering the exact same JSON value is not a change
        return
    invalidate_dependent_answers(state, question_id, old_value, value, is_correction=had_value, packet_context=packet_context)


def invalidate_dependent_answers(state, question_id: str, old_value, new_value, is_correction=True, packet_context=None) -> None:
    """Exact invalidation rules:
    1. structural-control edits move newly inapplicable answers to inactive scratch;
    2. changed (corrected) judgment/structural answers invalidate every declaration
       answer and clear draft/final confirmation;
    3. changed declarations clear draft/final confirmation only;
    4. changed identity answers clear draft/final confirmation only;
    5. inactive answers are never silently reactivated.

    A first-time answer is not a correction — it never wipes declaration answers,
    but any post-finish change to the answer mapping clears draft/confirmation."""
    is_declaration = _is_declaration_question(question_id)
    is_identity = _is_identity_question(question_id)
    is_control = question_id.startswith("sheet.#") or ".#" in question_id

    if is_control or not is_declaration:
        # structural invalidation: answers whose controlling prefix no longer
        # matches the new structural state become inactive.
        dependents = _structural_dependents(state, question_id, new_value, packet_context)
        for dep_id in dependents:
            entry = state["answers"].pop(dep_id, None)
            if entry is not None:
                state["inactive_answers"][dep_id] = entry

    if is_identity or is_declaration:
        _clear_draft_and_confirmation(state)
    else:
        # judgment or structural control
        if is_correction:
            # corrections invalidate every declaration answer — they are never
            # silently reused after the judgment basis changes
            for dep_id in list(state["answers"]):
                if _is_declaration_question(dep_id):
                    state["answers"].pop(dep_id)
        _clear_draft_and_confirmation(state)


def _structural_dependents(state, question_id, new_value, packet_context=None) -> list[str]:
    """Answers invalidated by a structural-control edit, computed from the
    control semantics of each driver."""
    dependents = []
    if (
        state["workflow"] == hi.RELEASE_DECISION and question_id.endswith(".decision")
        and question_id != "overall.decision" and new_value == "defer"
        and _answered(state["answers"], "overall.decision")[1] == "go"
    ):
        prerequisite_id = question_id[:-len(".decision")]
        packet = packet_context.get("release_packet", {}) if isinstance(packet_context, dict) else {}
        if _release_deferral_blocks_go(packet, prerequisite_id):
            dependents.extend(("overall.decision", "overall.reason"))
    elif ".#row_action" in question_id:
        prefix = question_id[: -len(".#row_action")]
        if new_value != "answer_row":
            for dep_id in state["answers"]:
                if dep_id.startswith(prefix + ".") and dep_id != question_id and ".#row_action" not in dep_id:
                    dependents.append(dep_id)
    elif ".#defect_count" in question_id:
        prefix = question_id[: -len(".#defect_count")]
        defect_prefix = prefix + ".defect_reports."
        count = new_value if isinstance(new_value, int) and not isinstance(new_value, bool) else 0
        for dep_id in state["answers"]:
            if dep_id.startswith(defect_prefix):
                rest = dep_id[len(defect_prefix):]
                try:
                    defect_index = int(rest.split(".", 1)[0])
                except ValueError:
                    defect_index = -1
                if defect_index < 0 or defect_index >= count:
                    dependents.append(dep_id)
    elif question_id == "sheet.#has_conflict_of_interest":
        if new_value is not True and "sheet.conflict_of_interest" in state["answers"]:
            dependents.append("sheet.conflict_of_interest")
    elif ".#has_" in question_id:
        # optional-field control: false invalidates the optional value answer
        base = question_id.replace(".#has_", ".")
        if new_value is not True and base in state["answers"]:
            dependents.append(base)
    elif question_id.endswith(".#external_reference_present"):
        base = question_id[: -len(".#external_reference_present")] + ".external_reference"
        if new_value is not True and base in state["answers"]:
            dependents.append(base)
    elif ".machine_visibility" in question_id:
        fp_id = question_id[: -len(".machine_visibility")] + ".machine_fingerprint"
        if new_value != "machine_detected" and fp_id in state["answers"]:
            dependents.append(fp_id)
    return dependents


# ---------- canonical sheet generation ----------

def build_canonical_sheet(driver, template_obj, answers, now):
    """Whitelisted mutable fields only; immutable template fields exactly
    preserved. Returns (sheet_or_None, problems)."""
    problems = []
    schema = driver["template_schema"]

    def value_of(question_id):
        entry = answers.get(question_id)
        return entry.get("value") if isinstance(entry, dict) else None

    if schema == SCHEMA_RELEASE:
        sheet = {
            **template_obj, "maintainer": value_of("maintainer"),
            "prerequisites": [
                {**row, **{field: value_of(f"{row['id']}.{field}") for field in ("decision", "reason")}}
                for row in template_obj["prerequisites"]
            ],
            "overall": {field: value_of(f"overall.{field}") for field in ("decision", "reason")},
        }
        return sheet, []
    if schema == SCHEMA_T7:
        sheet = json.loads(json.dumps(template_obj))
        sheet["reviewer_id"] = value_of("sheet.reviewer_id")
        verdicts = []
        for index, row in enumerate(template_obj.get("verdicts", [])):
            action = value_of(f"verdicts.{index}.#row_action")
            if action == "answer_row":
                new_row = dict(row)
                new_row["verdict"] = value_of(f"verdicts.{index}.verdict")
                new_row["duration_seconds"] = value_of(f"verdicts.{index}.duration_seconds")
                new_row["rationale"] = value_of(f"verdicts.{index}.rationale")
                if value_of(f"verdicts.{index}.#external_reference_present") is True:
                    new_row["external_reference"] = value_of(f"verdicts.{index}.external_reference")
                else:
                    new_row["external_reference"] = None
                verdicts.append(new_row)
            else:
                # leave_blank preserves the entire original template row exactly
                verdicts.append(dict(row))
        sheet["verdicts"] = verdicts
        sheet["reviewer_is_independent_human"] = value_of("sheet.reviewer_is_independent_human")
        sheet["not_packet_author_attestation"] = value_of("sheet.not_packet_author_attestation")
        return sheet, problems
    if schema == SCHEMA_TRACK_A_BLINDED:
        sheet = json.loads(json.dumps(template_obj))
        sheet["reviewer_id"] = value_of("sheet.reviewer_id")
        packets = []
        for index, row in enumerate(template_obj.get("packets", [])):
            new_row = dict(row)
            new_row["review_duration_seconds"] = value_of(f"packets.{index}.review_duration_seconds")
            new_row["notes"] = value_of(f"packets.{index}.notes")
            count = value_of(f"packets.{index}.#defect_count")
            reports = []
            if isinstance(count, int) and not isinstance(count, bool) and count >= 0:
                for defect_index in range(count):
                    dprefix = f"packets.{index}.defect_reports.{defect_index}"
                    defect = {
                        "defect_id": value_of(f"{dprefix}.defect_id"),
                        "description": value_of(f"{dprefix}.description"),
                        "in_scope": value_of(f"{dprefix}.in_scope"),
                        "confidence": value_of(f"{dprefix}.confidence"),
                    }
                    if value_of(f"{dprefix}.#has_function") is True:
                        defect["function"] = value_of(f"{dprefix}.function")
                    if value_of(f"{dprefix}.#has_line_start") is True:
                        defect["line_start"] = value_of(f"{dprefix}.line_start")
                    if value_of(f"{dprefix}.#has_line_end") is True:
                        defect["line_end"] = value_of(f"{dprefix}.line_end")
                    if value_of(f"{dprefix}.#has_severity") is True:
                        defect["severity"] = value_of(f"{dprefix}.severity")
                    reports.append(defect)
            new_row["defect_reports"] = reports
            packets.append(new_row)
        sheet["packets"] = packets
        sheet["completion_declaration"] = value_of("sheet.completion_declaration")
        return sheet, problems
    if schema == SCHEMA_TRACK_A_UNBLINDED:
        sheet = json.loads(json.dumps(template_obj))
        packets = []
        for index, packet in enumerate(template_obj.get("packets", [])):
            new_packet = dict(packet)
            findings = []
            for finding_index, finding in enumerate(packet.get("machine_findings", [])):
                new_finding = dict(finding)
                new_finding["adjudication"] = value_of(f"packets.{index}.machine_findings.{finding_index}.adjudication")
                new_finding["rationale"] = value_of(f"packets.{index}.machine_findings.{finding_index}.rationale")
                findings.append(new_finding)
            defects = []
            for defect_index, defect in enumerate(packet.get("blinded_defects", [])):
                new_defect = dict(defect)
                visibility = value_of(f"packets.{index}.blinded_defects.{defect_index}.machine_visibility")
                new_defect["machine_visibility"] = visibility
                if visibility == "machine_detected":
                    new_defect["machine_fingerprint"] = value_of(f"packets.{index}.blinded_defects.{defect_index}.machine_fingerprint")
                else:
                    # non-detected visibility emits null; inactive fingerprints never reused
                    new_defect["machine_fingerprint"] = None
                new_defect["rationale"] = value_of(f"packets.{index}.blinded_defects.{defect_index}.rationale")
                defects.append(new_defect)
            new_packet["machine_findings"] = findings
            new_packet["blinded_defects"] = defects
            packets.append(new_packet)
        sheet["packets"] = packets
        sheet["completion_declaration"] = value_of("sheet.completion_declaration")
        return sheet, problems
    if schema in POSITIVE_CONTROL_MODULES:
        sheet = json.loads(json.dumps(template_obj))
        rows = []
        any_decided = False
        for index, row in enumerate(template_obj.get("rows", [])):
            new_row = dict(row)
            decision = value_of(f"rows.{index}.decision")
            new_row["decision"] = decision
            new_row["rationale"] = value_of(f"rows.{index}.rationale")
            new_row["source_lines"] = value_of(f"rows.{index}.source_lines")
            if decision != "pending":
                any_decided = True
            rows.append(new_row)
        sheet["rows"] = rows
        if any_decided:
            sheet["adjudicator"] = value_of("sheet.adjudicator")
            # operational metadata generated mechanically at finish — never
            # operator-supplied, regenerated after any edit
            sheet["adjudicated_at_utc"] = now
            if value_of("sheet.#has_conflict_of_interest") is True:
                sheet["conflict_of_interest"] = value_of("sheet.conflict_of_interest")
            else:
                sheet["conflict_of_interest"] = None
            sheet["independence_declarations"] = {
                "not_machine_output_producer": value_of("sheet.independence_declarations.not_machine_output_producer"),
                "not_target_selector": value_of("sheet.independence_declarations.not_target_selector"),
                "not_audit_implementation_author": value_of("sheet.independence_declarations.not_audit_implementation_author"),
            }
        else:
            sheet["adjudicator"] = None
            sheet["adjudicated_at_utc"] = None
            sheet["conflict_of_interest"] = None
            sheet["independence_declarations"] = {
                "not_machine_output_producer": None,
                "not_target_selector": None,
                "not_audit_implementation_author": None,
            }
        return sheet, problems
    return None, ["unsupported driver schema"]


# whitelisted mutable canonical-field paths per driver schema; everything else
# must remain byte-value exactly equal to the pristine template
def _mutable_paths(schema) -> set:
    if schema == SCHEMA_T7:
        return {
            ("reviewer_id",), ("reviewer_is_independent_human",), ("not_packet_author_attestation",),
            ("verdicts", "*", "verdict"), ("verdicts", "*", "duration_seconds"),
            ("verdicts", "*", "rationale"), ("verdicts", "*", "external_reference"),
        }
    if schema == SCHEMA_TRACK_A_BLINDED:
        return {
            ("reviewer_id",), ("completion_declaration",),
            ("packets", "*", "review_duration_seconds"), ("packets", "*", "notes"), ("packets", "*", "defect_reports"),
        }
    if schema == SCHEMA_TRACK_A_UNBLINDED:
        return {
            ("completion_declaration",),
            ("packets", "*", "machine_findings", "*", "adjudication"),
            ("packets", "*", "machine_findings", "*", "rationale"),
            ("packets", "*", "blinded_defects", "*", "machine_visibility"),
            ("packets", "*", "blinded_defects", "*", "machine_fingerprint"),
            ("packets", "*", "blinded_defects", "*", "rationale"),
        }
    if schema in POSITIVE_CONTROL_MODULES:
        return {
            ("adjudicator",), ("adjudicated_at_utc",), ("conflict_of_interest",), ("independence_declarations",),
            ("rows", "*", "decision"), ("rows", "*", "rationale"), ("rows", "*", "source_lines"),
        }
    return set()


def _template_immutability_problems(schema, template_obj, sheet_obj) -> list[str]:
    """Exact immutability/carryover validation: every canonical field outside the
    driver whitelist must equal the pristine template value exactly. List indexes
    align by position in template row order; whitelisted list fields are skipped
    as units (their internal shape is validated separately)."""
    problems = []
    whitelist = _mutable_paths(schema)

    def is_mutable(path) -> bool:
        for pattern in whitelist:
            if len(pattern) != len(path):
                continue
            if all(p == "*" or p == segment for p, segment in zip(pattern, path)):
                return True
        return False

    def _indexed_walk(tpl, gen, path):
        if isinstance(tpl, dict) and isinstance(gen, dict):
            for key in tpl:
                sub = path + (key,)
                if is_mutable(sub) or is_mutable(tuple("*" if seg.isdigit() else seg for seg in sub)):
                    continue
                if key not in gen:
                    problems.append(f"immutable key missing at {_fmt_path(sub)}")
                    continue
                _indexed_walk(tpl[key], gen[key], sub)
            for key in gen:
                if key not in tpl:
                    sub = path + (key,)
                    if not is_mutable(sub) and not is_mutable(tuple("*" if seg.isdigit() else seg for seg in sub)):
                        problems.append(f"immutable key added at {_fmt_path(sub)}")
        elif isinstance(tpl, list) and isinstance(gen, list):
            if len(tpl) != len(gen):
                problems.append(f"immutable list length changed at {_fmt_path(path)}")
                return
            for index, (t_item, g_item) in enumerate(zip(tpl, gen)):
                _indexed_walk(t_item, g_item, path + (str(index),))
        else:
            if tpl != gen:
                problems.append(f"immutable field {_fmt_path(path)} differs from the pristine template")

    if isinstance(template_obj, dict) and isinstance(sheet_obj, dict):
        _indexed_walk(template_obj, sheet_obj, ())
    return problems


def _fmt_path(path) -> str:
    return ".".join(str(segment) for segment in path) or "<root>"


def validate_generated_sheet(driver, sheet_obj, packet_context, evidence_root=None):
    """Returns (problems, validation_scope). Authoritative workflow validation
    requiring coordinator-private keys is honestly labelled shape-only; the
    starlette evidence-root validation is authoritative because the pinned
    evidence is reviewer-visible. If the evidence root cannot be read or
    validated the result fails closed rather than degrading silently."""
    schema = driver["template_schema"]
    if schema == SCHEMA_RELEASE:
        try:
            release.validate_sheet(packet_context["release_packet_raw"], release.canonical_bytes(sheet_obj))
        except ValueError as exc:
            return [str(exc)], SCOPE_RELEASE
        return [], SCOPE_RELEASE
    problems = []
    scope = SCOPE_LOCAL_SHAPE
    template_obj = packet_context.get("template_obj") if isinstance(packet_context, dict) else None
    if template_obj is not None:
        problems.extend(_template_immutability_problems(schema, template_obj, sheet_obj))
    if schema == SCHEMA_T7:
        if not isinstance(sheet_obj.get("reviewer_id"), str) or not sheet_obj["reviewer_id"]:
            problems.append("reviewer_id must be a non-empty string")
        if hi.pseudonym_problem(sheet_obj.get("reviewer_id")):
            problems.append(f"reviewer_id rejected: {hi.pseudonym_problem(sheet_obj.get('reviewer_id'))}")
        for index, row in enumerate(sheet_obj.get("verdicts", [])):
            verdict = row.get("verdict")
            if verdict == "":
                # blank rows are allowed — byte-structure exact template rows
                if row.get("duration_seconds") is not None or row.get("rationale") != "" or row.get("external_reference") is not None:
                    problems.append(f"verdict row {index} partially filled blank row")
                continue
            if verdict not in T7_VERDICT_VALUES:
                problems.append(f"verdict row {index} verdict outside the allowed vocabulary")
            duration = row.get("duration_seconds")
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration < 0:
                problems.append(f"verdict row {index} invalid duration_seconds")
            if not isinstance(row.get("rationale"), str) or not row["rationale"]:
                problems.append(f"verdict row {index} answered without a non-empty rationale")
            ext = row.get("external_reference")
            if ext is not None and (not isinstance(ext, str) or not ext):
                problems.append(f"verdict row {index} external_reference must be null or a non-empty string")
        if sheet_obj.get("reviewer_is_independent_human") is not True:
            problems.append("reviewer_is_independent_human is not true — false declarations are never corrected; finish fails honestly")
        if sheet_obj.get("not_packet_author_attestation") is not True:
            problems.append("not_packet_author_attestation is not true — false declarations are never corrected; finish fails honestly")
    elif schema == SCHEMA_TRACK_A_BLINDED:
        if not isinstance(sheet_obj.get("reviewer_id"), str) or not sheet_obj["reviewer_id"]:
            problems.append("reviewer_id must be a non-empty string")
        if hi.pseudonym_problem(sheet_obj.get("reviewer_id")):
            problems.append(f"reviewer_id rejected: {hi.pseudonym_problem(sheet_obj.get('reviewer_id'))}")
        if sheet_obj.get("completion_declaration") is not True:
            problems.append("completion_declaration is not true — finish fails honestly rather than correcting it")
        for index, row in enumerate(sheet_obj.get("packets", [])):
            duration = row.get("review_duration_seconds")
            if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
                problems.append(f"packet row {index} lacks positive review duration")
            if not isinstance(row.get("notes"), str):
                problems.append(f"packet row {index} notes must be a string")
            seen = set()
            for defect_index, defect in enumerate(row.get("defect_reports", [])):
                label = f"packet row {index} defect {defect_index}"
                defect_id = defect.get("defect_id")
                if not isinstance(defect_id, str) or not defect_id.strip():
                    problems.append(f"{label}: empty defect_id")
                elif defect_id in seen:
                    problems.append(f"{label}: duplicate defect_id")
                else:
                    seen.add(defect_id)
                if not isinstance(defect.get("description"), str) or not defect["description"].strip():
                    problems.append(f"{label}: empty description")
                if not isinstance(defect.get("in_scope"), bool):
                    problems.append(f"{label}: in_scope must be boolean")
                if defect.get("confidence") not in TRACK_A_CONFIDENCE_VALUES:
                    problems.append(f"{label}: invalid confidence")
                for text_key in ("function", "severity"):
                    if text_key in defect and (not isinstance(defect[text_key], str) or not defect[text_key].strip()):
                        problems.append(f"{label}: {text_key} must be a non-empty string")
                for line_key in ("line_start", "line_end"):
                    if line_key in defect and (
                        isinstance(defect[line_key], bool) or not isinstance(defect[line_key], int) or defect[line_key] <= 0
                    ):
                        problems.append(f"{label}: {line_key} must be positive integer")
                if "line_start" in defect and "line_end" in defect:
                    start, end = defect["line_start"], defect["line_end"]
                    if isinstance(start, int) and isinstance(end, int) and not isinstance(start, bool) and not isinstance(end, bool) and start > 0 and end > 0 and end < start:
                        problems.append(f"{label}: line_end before line_start")
    elif schema == SCHEMA_TRACK_A_UNBLINDED:
        if sheet_obj.get("completion_declaration") is not True:
            problems.append("completion_declaration is not true — finish fails honestly rather than correcting it")
        for index, packet in enumerate(sheet_obj.get("packets", [])):
            fingerprints = {
                finding.get("fingerprint") for finding in packet.get("machine_findings", []) if isinstance(finding, dict)
            }
            for finding_index, finding in enumerate(packet.get("machine_findings", [])):
                label = f"packet {index} machine finding {finding_index}"
                if finding.get("adjudication") not in TRACK_A_ADJUDICATION_VALUES:
                    problems.append(f"{label}: invalid adjudication")
                if not isinstance(finding.get("rationale"), str) or not finding["rationale"].strip():
                    problems.append(f"{label}: empty rationale")
            for defect_index, defect in enumerate(packet.get("blinded_defects", [])):
                label = f"packet {index} blinded defect {defect_index}"
                if defect.get("machine_visibility") not in TRACK_A_VISIBILITY_VALUES:
                    problems.append(f"{label}: invalid machine_visibility")
                fingerprint = defect.get("machine_fingerprint")
                if defect.get("machine_visibility") == "machine_detected":
                    if not isinstance(fingerprint, str) or not SHA256_RE.match(fingerprint) or fingerprint not in fingerprints:
                        problems.append(f"{label}: machine_detected requires a fingerprint of a machine finding in the same packet")
                elif fingerprint is not None:
                    problems.append(f"{label}: machine_fingerprint must be null unless machine_detected")
                if not isinstance(defect.get("rationale"), str) or not defect["rationale"].strip():
                    problems.append(f"{label}: empty rationale")
        # exact template immutability/carryover checks
        problems.extend(_unblinded_immutability_problems(sheet_obj))
    elif schema in POSITIVE_CONTROL_MODULES:
        scope = SCOPE_EVIDENCE_ROOT
        if evidence_root is None:
            problems.append("evidence root unavailable — validation fails closed rather than degrading to shape-only")
        else:
            try:
                validation = POSITIVE_CONTROL_MODULES[schema].validate_adjudication_document(sheet_obj, Path(evidence_root))
            except (OSError, ValueError) as exc:
                validation = [f"evidence root validation failed closed: {exc}"]
            problems.extend(validation)
    return problems, scope


def _unblinded_immutability_problems(sheet_obj) -> list[str]:
    """Immutability self-check inside validate_generated_sheet: wizard output
    derives from the pristine template and never mutates immutable fields —
    this validates structural invariants of the generated object itself."""
    problems = []
    if not isinstance(sheet_obj.get("blinded_verdicts_sha256"), str) or not SHA256_RE.match(sheet_obj.get("blinded_verdicts_sha256", "")):
        problems.append("blinded_verdicts_sha256 must remain a valid sha256")
    if not isinstance(sheet_obj.get("manifest_sha256"), str) or not SHA256_RE.match(sheet_obj.get("manifest_sha256", "")):
        problems.append("manifest_sha256 must remain a valid sha256")
    return problems


# ---------- state projection ----------

def recompute_state_projection(session_dir, state):
    """Recompute (status, inconsistencies) — the stored status is a cache and
    never overrides recomputation. Draft drift is detected, never repaired."""
    inconsistencies = []
    draft_path = Path(session_dir) / DRAFT_FILENAME
    if state["draft_sha256"] is not None:
        if not os.path.lexists(draft_path):
            inconsistencies.append("draft file missing — draft metadata invalid")
        else:
            problem = ec.read_source_problem(draft_path)
            if problem is not None:
                inconsistencies.append(f"draft file unreadable under closure: {problem}")
            else:
                try:
                    actual = sha256_hex(ec.closed_read_bytes(draft_path))
                except OSError:
                    actual = None
                if actual != state["draft_sha256"]:
                    inconsistencies.append("draft file bytes differ from draft_sha256 — digest drift; confirmation invalid")
    if state["final_confirmation"] is not None:
        confirmation = state["final_confirmation"]
        if state["draft_sha256"] is None or confirmation["sheet_sha256"] != state["draft_sha256"]:
            inconsistencies.append("final confirmation does not match the current draft digest")
    status = "in_progress"
    if inconsistencies:
        return "in_progress", inconsistencies
    if state["final_confirmation"] is not None and state["draft_sha256"] is not None:
        return "final_confirmed", []
    if state["draft_sha256"] is not None:
        return "draft_generated", []
    return status, []


# ---------- shared command helpers ----------

def _fail(problem, **extra):
    out = {"status": "error", "problem": problem}
    out.update(extra)
    print(json.dumps(out, sort_keys=True))
    return 1


def _session_problem(session_dir):
    return hi.session_dir_problem(Path(session_dir))


def _load_inputs(driver, args, need_binding=True):
    """Closure-read template + input artifacts. Returns dict or problem string."""
    template_raw, template_obj, problems = load_closed_strict_json(args.template)
    if problems:
        return {"problems": problems}
    driver_selected, driver_problems = select_driver(template_obj)
    if driver_problems:
        return {"problems": driver_problems}
    if driver_selected["template_schema"] != driver["template_schema"]:
        return {"problems": ["template schema does not match the session driver"]}
    input_raws = []
    input_objects = []
    input_sha256s = []
    seen_digests = set()
    for input_path in args.input_artifact:
        raw, obj, input_problems = load_closed_strict_json(input_path)
        if input_problems:
            return {"problems": input_problems}
        digest = sha256_hex(raw)
        if digest in seen_digests:
            return {"problems": [f"duplicate input artifact digest {digest} — ambiguous cohort binding refused"]}
        seen_digests.add(digest)
        input_raws.append(raw)
        input_objects.append(obj)
        input_sha256s.append(digest)
    if len(set(str(Path(p)) for p in args.input_artifact)) != len(args.input_artifact):
        return {"problems": ["duplicate input artifact paths refused"]}
    return {
        "template_raw": template_raw,
        "template_obj": template_obj,
        "template_sha256": sha256_hex(template_raw),
        "input_raws": input_raws,
        "input_objects": input_objects,
        "input_sha256s": input_sha256s,
        "problems": [],
    }


def _load_verified_session_state(args):
    """Common state-command pipeline: session closure, driver selection from a
    freshly read template, state load+validation, exact digest/binding
    verification. Returns (state, context, problem_output_or_None)."""
    session_dir = Path(args.session_dir)
    problem = _session_problem(session_dir)
    if problem:
        return None, None, (problem,)
    if not session_dir.is_dir():
        return None, None, (f"session dir missing: {session_dir}",)
    template_raw, template_obj, problems = load_closed_strict_json(args.template)
    if problems:
        return None, None, tuple(problems)
    driver, driver_problems = select_driver(template_obj)
    if driver_problems:
        return None, None, tuple(driver_problems)
    inputs = _load_inputs(driver, args)
    if inputs["problems"]:
        return None, None, tuple(inputs["problems"])
    state, state_problems = load_wizard_state(session_dir)
    if state_problems:
        return None, None, tuple(state_problems)
    mismatches = []
    if state["template_sha256"] != inputs["template_sha256"]:
        mismatches.append("template digest drift — refusing to resume")
    if sorted(inputs["input_sha256s"]) != state["input_artifact_sha256s"]:
        mismatches.append("input artifact digest drift — refusing to resume")
    challenge_path = session_dir / "challenge.json"
    challenge_raw, challenge_obj, challenge_problems = load_closed_strict_json(challenge_path)
    if challenge_problems:
        return None, None, tuple(challenge_problems)
    if sha256_hex(challenge_raw) != state["challenge_sha256"]:
        mismatches.append("challenge digest mismatch — wizard state does not belong to this session/challenge")
    if challenge_obj["intake_session_id"] != state["intake_session_id"]:
        mismatches.append("intake session id mismatch — replayed state refused")
    binding = cohort_binding_digest(driver, state["template_sha256"], state["input_artifact_sha256s"])
    if binding != state["cohort_binding_sha256"] or binding != challenge_obj["cohort_binding_sha256"]:
        mismatches.append("cohort binding chain mismatch — state/challenge binding inconsistent")
    if driver["question_plan_version"] != state["question_plan_version"]:
        mismatches.append("question plan version mismatch — refusing to reinterpret old answers")
    if mismatches:
        return None, None, tuple(mismatches)
    if driver["template_schema"] == SCHEMA_RELEASE:
        coverage = validate_input_coverage(driver, template_obj, inputs["input_objects"], input_raws=inputs["input_raws"])
        if coverage:
            return None, None, tuple(coverage)
    packet_context, context_problems = build_packet_context(
        driver, inputs["input_objects"], evidence_root=getattr(args, "evidence_root", None), input_raws=inputs["input_raws"],
    )
    if context_problems:
        return None, None, tuple(context_problems)
    packet_context["template_obj"] = template_obj
    context = {
        "driver": driver,
        "template_obj": template_obj,
        "packet_context": packet_context,
        "challenge": challenge_obj,
        "input_objects": inputs["input_objects"],
        "input_sha256s": inputs["input_sha256s"],
    }
    return state, context, None


def _require_active_question(plan, question_id):
    for question in plan:
        if question["question_id"] == question_id:
            return question
    return None


# ---------- CLI commands ----------

def cmd_binding_digest(args) -> int:
    template_raw, template_obj, problems = load_closed_strict_json(args.template)
    if problems:
        return _fail("; ".join(problems))
    driver, driver_problems = select_driver(template_obj)
    if driver_problems:
        return _fail("; ".join(driver_problems))
    input_sha256s = []
    seen = set()
    input_objects = []
    input_raws = []
    for input_path in args.input_artifact:
        raw, obj, input_problems = load_closed_strict_json(input_path)
        if input_problems:
            return _fail("; ".join(input_problems))
        digest = sha256_hex(raw)
        if digest in seen:
            return _fail(f"duplicate input artifact digest {digest} — ambiguous cohort binding refused")
        seen.add(digest)
        input_sha256s.append(digest)
        input_objects.append(obj)
        input_raws.append(raw)
    paths = [str(Path(p)) for p in args.input_artifact]
    if len(set(paths)) != len(paths):
        return _fail("duplicate input artifact paths refused")
    coverage = validate_input_coverage(driver, template_obj, input_objects, input_raws=input_raws)
    if coverage:
        return _fail("; ".join(coverage))
    digest = cohort_binding_digest(driver, sha256_hex(template_raw), input_sha256s)
    print(json.dumps({
        "status": "binding_digest",
        "cohort_binding_sha256": digest,
        "template_sha256": sha256_hex(template_raw),
    }, sort_keys=True))
    return 0


def cmd_start(args) -> int:
    session_dir = Path(args.session_dir)
    problem = _session_problem(session_dir)
    if problem:
        return _fail(problem)
    if not session_dir.is_dir():
        return _fail(f"session dir missing: {session_dir}")
    state_path = session_dir / STATE_FILENAME
    if os.path.lexists(state_path):
        return _fail(
            "wizard-state.json already exists — start never overwrites scratch state; "
            "resume with next/run/status against this session directory"
        )
    template_raw, template_obj, problems = load_closed_strict_json(args.template)
    if problems:
        return _fail("; ".join(problems))
    driver, driver_problems = select_driver(template_obj)
    if driver_problems:
        return _fail("; ".join(driver_problems))
    input_objects = []
    input_raws = []
    input_sha256s = []
    seen = set()
    for input_path in args.input_artifact:
        raw, obj, input_problems = load_closed_strict_json(input_path)
        if input_problems:
            return _fail("; ".join(input_problems))
        digest = sha256_hex(raw)
        if digest in seen:
            return _fail(f"duplicate input artifact digest {digest} — ambiguous cohort binding refused")
        seen.add(digest)
        input_objects.append(obj)
        input_raws.append(raw)
        input_sha256s.append(digest)
    paths = [str(Path(p)) for p in args.input_artifact]
    if len(set(paths)) != len(paths):
        return _fail("duplicate input artifact paths refused")
    coverage = validate_input_coverage(driver, template_obj, input_objects, input_raws=input_raws)
    if coverage:
        return _fail("; ".join(coverage))
    if driver["template_schema"] == SCHEMA_TRACK_A_BLINDED:
        spoilers = []
        for index, obj in enumerate(input_objects):
            spoilers.extend(blinding_spoiler_problems(obj, f"input artifact {index}"))
        spoilers.extend(blinding_spoiler_problems(template_obj, "template"))
        if spoilers:
            return _fail("; ".join(spoilers))
    pristine = validate_pristine_template(driver, template_obj)
    if pristine:
        return _fail("; ".join(pristine), rejection="prefilled_template_refused")
    template_sha256 = sha256_hex(template_raw)
    binding = cohort_binding_digest(driver, template_sha256, input_sha256s)
    challenge, challenge_sha256, challenge_problems = load_and_verify_challenge(session_dir, driver, binding)
    if challenge_problems:
        return _fail("; ".join(challenge_problems))
    prior_sha256 = None
    if driver["requires_prior_session"]:
        prior_problems = verify_track_a_prior_stage(driver, challenge, template_obj, args.prior_session_dir)
        if prior_problems:
            return _fail("; ".join(prior_problems))
        prior_dir = Path(args.prior_session_dir)
        prior_raw = ec.closed_read_bytes(prior_dir / "provenance.json")
        prior_sha256 = sha256_hex(prior_raw)
    if driver["requires_evidence_root"] and args.evidence_root is None:
        return _fail(f"{_positive_control_label(driver)} positive control requires --evidence-root")
    packet_context, context_problems = build_packet_context(
        driver, input_objects, evidence_root=args.evidence_root, input_raws=input_raws,
    )
    if context_problems:
        return _fail("; ".join(context_problems))
    context = {
        "question_plan_version": driver["question_plan_version"],
        "intake_session_id": challenge["intake_session_id"],
        "challenge_sha256": challenge_sha256,
        "workflow": driver["workflow"],
        "sheet_kind": driver["sheet_kind"],
        "review_stage": driver["review_stage"],
        "reviewer_pseudonym": challenge["reviewer_pseudonym"],
        "cohort_binding_sha256": binding,
        "template_sha256": template_sha256,
        "template_byte_count": len(template_raw),
        "input_artifact_sha256s": input_sha256s,
        "prior_session_provenance_sha256": prior_sha256,
    }
    state = initial_state(context)
    question_count = _plan_question_count(driver, template_obj, packet_context, state["answers"])
    try:
        ec.atomic_replace_bytes(state_path, hi.canonical_bytes(state), private=True)
    except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
        return _fail(f"wizard state write failed — no state recorded: {exc}")
    print(json.dumps({
        "status": "wizard_started",
        "driver": driver["driver_id"],
        "schema": driver["template_schema"],
        "question_plan_version": driver["question_plan_version"],
        "question_count": question_count,
    }, sort_keys=True))
    return 0


def cmd_next(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    question = _first_unanswered_lazy(context["driver"], context["template_obj"], context["packet_context"], state["answers"])
    if question is None:
        print(json.dumps({"status": "ready_to_finish"}, sort_keys=True))
        return 0
    print(json.dumps({
        "status": "question",
        "question_id": question["question_id"],
        "input_kind": question["input_kind"],
        "prompt": question["prompt"],
        "enum_values": question["enum_values"],
        "control_only": question["control_only"],
    }, sort_keys=True))
    return 0


def cmd_answer(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    question = _find_active_question_lazy(context["driver"], context["template_obj"], context["packet_context"], state["answers"], args.question_id)
    if question is None:
        return _fail("question is not active in the recomputed plan")
    value, parse_problem = parse_answer_value(question, args.literal)
    if parse_problem is not None:
        return _fail(parse_problem, question_id=args.question_id)
    range_problems = _range_problems(question, value)
    if range_problems:
        return _fail("; ".join(range_problems), question_id=args.question_id)
    record_answer(state, args.question_id, value, context["packet_context"])
    projection, inconsistencies = recompute_state_projection(Path(args.session_dir), state)
    unanswered_after = _first_unanswered_lazy(context["driver"], context["template_obj"], context["packet_context"], state["answers"])
    if not inconsistencies and unanswered_after is None and projection == "in_progress":
        projection = "ready_to_finish"
    state["status"] = projection
    try:
        write_wizard_state(Path(args.session_dir), state)
    except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
        return _fail(f"state write failed: {exc}")
    print(json.dumps({"status": "answer_recorded", "question_id": args.question_id}, sort_keys=True))
    return 0


def cmd_run(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    session_dir = Path(args.session_dir)
    recorded = 0
    # a single lazy cursor is kept across the whole loop: run-mode only ever
    # appends answers to the first unanswered question in plan order, so the
    # scan position is monotonically non-decreasing and total work stays
    # linear in the plan size instead of quadratic. the generator evaluates
    # every conditional expansion lazily after the controlling answer is
    # recorded, so the question sequence is identical to a fresh full recompute
    items = _iter_plan_items(context["driver"], context["template_obj"], context["packet_context"], state["answers"])
    current_item = None

    def advance():
        nonlocal current_item
        if current_item is not None:
            answered, _v = _answered(state["answers"], current_item[0])
            if not answered:
                return _question(*current_item)
        for item in items:
            answered, _v = _answered(state["answers"], item[0])
            if not answered:
                current_item = item
                return _question(*item)
        current_item = None
        return None

    while True:
        question = advance()
        if question is None:
            print(json.dumps({"status": "ready_to_finish", "answers_recorded": recorded}, sort_keys=True))
            return 0
        enum_note = f" values: {'/'.join(question['enum_values'])}" if question["enum_values"] else ""
        print(f"question {question['question_id']} ({question['input_kind']}{enum_note}): {question['prompt']}", file=sys.stderr)
        line = sys.stdin.readline()
        if line == "":
            # EOF/Ctrl-D — stop and resume later; never completion or confirmation
            print(json.dumps({"status": "run_paused", "answers_recorded": recorded}, sort_keys=True))
            return 0
        # the logical answer is the input line without its line terminator
        literal = line[:-1] if line.endswith("\n") else line
        if literal.endswith("\r"):
            literal = literal[:-1]
        value, parse_problem = parse_answer_value(question, literal)
        if parse_problem is not None:
            print(f"input rejected: {parse_problem}", file=sys.stderr)
            continue
        range_problems = _range_problems(question, value)
        if range_problems:
            print(f"input rejected: {'; '.join(range_problems)}", file=sys.stderr)
            continue
        record_answer(state, question["question_id"], value, context["packet_context"])
        projection, inconsistencies = recompute_state_projection(session_dir, state)
        if not inconsistencies and advance() is None and projection == "in_progress":
            projection = "ready_to_finish"
        state["status"] = projection
        try:
            write_wizard_state(session_dir, state)
        except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
            print(json.dumps({"status": "error", "problem": f"state write failed: {exc}"}, sort_keys=True))
            return 1
        recorded += 1


def cmd_status(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    answered_ids, unanswered_ids = _plan_answered_unanswered_ids(context["driver"], context["template_obj"], context["packet_context"], state["answers"])
    projection, inconsistencies = recompute_state_projection(Path(args.session_dir), state)
    if not inconsistencies and not unanswered_ids and projection == "in_progress":
        projection = "ready_to_finish"
    out = {
        "status": projection,
        "driver": context["driver"]["driver_id"],
        "answered_question_ids": answered_ids,
        "unanswered_question_ids": unanswered_ids,
        "inactive_answer_count": len(state["inactive_answers"]),
        "draft_sha256": state["draft_sha256"],
        "confirmation_valid": state["final_confirmation"] is not None and not inconsistencies,
    }
    if inconsistencies:
        out["inconsistencies"] = inconsistencies
    print(json.dumps(out, sort_keys=True))
    return 0


def sheet_identity_key(driver):
    if driver["template_schema"] == SCHEMA_RELEASE:
        return "maintainer"
    return "adjudicator" if driver["template_schema"] in POSITIVE_CONTROL_MODULES else "reviewer_id"


def cmd_finish(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    driver = context["driver"]
    if driver["requires_evidence_root"] and getattr(args, "evidence_root", None) is None:
        return _fail(f"{_positive_control_label(driver)} positive control finish requires --evidence-root")
    unanswered = _first_unanswered_lazy(driver, context["template_obj"], context["packet_context"], state["answers"])
    if unanswered is not None:
        return _fail(f"active question {unanswered['question_id']} is unanswered", validation_scope="unfinished")
    generated_at = _utcnow()
    sheet, build_problems = build_canonical_sheet(driver, context["template_obj"], state["answers"], generated_at)
    if build_problems:
        return _fail("; ".join(build_problems), validation_scope="build")
    validation, scope = validate_generated_sheet(driver, sheet, context["packet_context"], evidence_root=getattr(args, "evidence_root", None))
    if validation:
        return _fail("; ".join(validation), validation_scope=scope)
    # reviewer identity is mechanically bound to the challenge pseudonym
    identity = sheet.get(sheet_identity_key(driver))
    if identity is not None and identity != context["challenge"]["reviewer_pseudonym"]:
        return _fail("reviewer/adjudicator identity does not exactly equal the challenge reviewer pseudonym", validation_scope=scope)
    encoded = canonical_sheet_bytes(sheet)
    if not 1 <= len(encoded) <= MAX_SHEET_BYTES:
        return _fail(
            f"canonical sheet byte count {len(encoded)} outside the capturable range 1..{MAX_SHEET_BYTES} — "
            "failing honestly rather than splitting or compressing",
            validation_scope=scope,
        )
    draft_path = Path(args.session_dir) / DRAFT_FILENAME
    digest = sha256_hex(encoded)
    try:
        ec.atomic_replace_bytes(draft_path, encoded, private=True)
    except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
        return _fail(f"draft write failed — no success digest printed: {exc}", validation_scope=scope)
    state["draft_sha256"] = digest
    state["draft_byte_count"] = len(encoded)
    state["draft_generated_at_utc"] = generated_at
    state["final_confirmation"] = None
    state["status"] = "draft_generated"
    try:
        write_wizard_state(Path(args.session_dir), state)
    except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
        return _fail(f"state write failed: {exc}", validation_scope=scope)
    print(json.dumps({
        "status": "draft_generated",
        "draft_sha256": digest,
        "draft_byte_count": len(encoded),
        "validation_scope": scope,
        "draft_path": DRAFT_FILENAME,
    }, sort_keys=True))
    return 0


def cmd_review(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    draft_path = Path(args.session_dir) / DRAFT_FILENAME
    if state["draft_sha256"] is None or not os.path.lexists(draft_path):
        return _fail("no current draft — run finish first")
    _projection, inconsistencies = recompute_state_projection(Path(args.session_dir), state)
    stale = bool(inconsistencies)
    print(json.dumps({
        "status": "draft_review",
        "draft_path": DRAFT_FILENAME,
        "draft_sha256": state["draft_sha256"],
        "draft_byte_count": state["draft_byte_count"],
        "draft_generated_at_utc": state["draft_generated_at_utc"],
        "current": not stale,
        "validation_scope": SCOPE_EVIDENCE_ROOT if context["driver"]["requires_evidence_root"] else SCOPE_LOCAL_SHAPE,
    }, sort_keys=True))
    return 0


def cmd_confirm(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    supplied = args.sheet_sha256
    if not isinstance(supplied, str) or not SHA256_RE.match(supplied):
        return _fail("sheet-sha256 must be exact 64 lowercase hex — a bare yes/no is never confirmation")
    if state["draft_sha256"] is None:
        return _fail("no draft exists — run finish first")
    if supplied != state["draft_sha256"]:
        return _fail("supplied digest does not exactly equal the current draft digest — confirmation refused")
    _projection, inconsistencies = recompute_state_projection(Path(args.session_dir), state)
    if inconsistencies:
        return _fail("; ".join(inconsistencies))
    driver = context["driver"]
    if driver["requires_evidence_root"] and getattr(args, "evidence_root", None) is None:
        return _fail(f"{_positive_control_label(driver)} positive control confirm requires --evidence-root")
    draft_path = Path(args.session_dir) / DRAFT_FILENAME
    sheet_raw, sheet_obj, sheet_problems = load_closed_strict_json(draft_path)
    if sheet_problems:
        return _fail("; ".join(sheet_problems))
    if sha256_hex(sheet_raw) != state["draft_sha256"]:
        return _fail("draft file bytes differ from draft_sha256 — digest drift; confirmation invalid")
    validation, scope = validate_generated_sheet(driver, sheet_obj, context["packet_context"], evidence_root=getattr(args, "evidence_root", None))
    if validation:
        return _fail("; ".join(validation), validation_scope=scope)
    state["final_confirmation"] = {"sheet_sha256": supplied, "confirmed_at_utc": _utcnow()}
    state["status"] = "final_confirmed"
    try:
        write_wizard_state(Path(args.session_dir), state)
    except (OSError, ec.SymlinkTargetRefused, ec.OverwriteConflict) as exc:
        return _fail(f"state write failed: {exc}")
    print(json.dumps({"status": "final_confirmed", "sheet_sha256": supplied}, sort_keys=True))
    return 0


def cmd_handoff(args) -> int:
    state, context, failure = _load_verified_session_state(args)
    if failure:
        return _fail("; ".join(failure))
    if context["driver"]["template_schema"] == SCHEMA_RELEASE:
        return _fail("release decision handoff uses human_intake_completion.py export, prepare, and attest")
    projection, inconsistencies = recompute_state_projection(Path(args.session_dir), state)
    if state["final_confirmation"] is None or projection != "final_confirmed" or inconsistencies:
        return _fail("handoff requires final_confirmed state — wizard completion never authorizes capture or seal")
    print(json.dumps({
        "status": "handoff_instructions",
        "note": (
            "these are manual instructions only — the wizard never executes them; "
            "evidence strength direct-human-terminal is claimed channel metadata only, never proof of humanity"
        ),
        "evidence_strength": "direct-human-terminal",
        "steps": [
            {
                "step": 1,
                "command": "python3 scripts/human_intake.py capture",
                "args": {
                    "session_dir": ".",
                    "purpose": "judgment-answer",
                    "channel": "manual-terminal",
                    "capture_method": "direct-entry",
                    "raw_file": "wizard-draft-sheet.json",
                },
            },
            {"step": 2, "command": "python3 scripts/human_intake.py materialize", "args": {"session_dir": "."}},
            {
                "step": 3,
                "command": "external canonical validation, then python3 scripts/human_intake.py record-validation",
                "args": {"session_dir": "."},
            },
            {"step": 4, "command": "python3 scripts/human_intake.py present", "args": {"session_dir": "."}},
            {
                "step": 5,
                "command": "reviewer manually captures the exact attestation object through human_intake.py capture",
                "args": {"session_dir": "."},
            },
            {
                "step": 6,
                "command": "reviewer explicitly selects artifact indexes and runs human_intake.py seal",
                "args": {"session_dir": "."},
            },
        ],
    }, sort_keys=True))
    return 0


# ---------- parser ----------

def _add_session_input_args(parser, include_input=True):
    parser.add_argument("--session-dir", required=True)
    parser.add_argument("--template", required=True)
    if include_input:
        parser.add_argument("--input-artifact", required=True, action="append")
    parser.add_argument("--prior-session-dir", default=None)
    parser.add_argument("--evidence-root", default=None)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "I2 manual terminal wizard — handoff-only convenience layer over I1 human intake. "
            "Wizard state/draft are private regenerable scratch, never evidence, never attestation, "
            "never proof of humanity, independence, verdict truth, approval, correctness, adequacy, "
            "or production acceptance."
        )
    )
    sub = parser.add_subparsers(dest="command", required=True)

    binding = sub.add_parser("binding-digest", help="compute the cohort binding digest without any write")
    binding.add_argument("--template", required=True)
    binding.add_argument("--input-artifact", required=True, action="append")
    binding.set_defaults(func=cmd_binding_digest)

    start = sub.add_parser("start", help="validate binding and initialize wizard scratch state")
    _add_session_input_args(start)
    start.set_defaults(func=cmd_start)

    next_cmd = sub.add_parser("next", help="print exactly one active question")
    _add_session_input_args(next_cmd)
    next_cmd.set_defaults(func=cmd_next)

    answer = sub.add_parser("answer", help="record one exact lexical answer (also the correction path)")
    _add_session_input_args(answer)
    answer.add_argument("--question-id", required=True)
    answer.add_argument("--literal", required=True)
    answer.set_defaults(func=cmd_answer)

    run = sub.add_parser("run", help="interactive question loop (prompts on stderr)")
    _add_session_input_args(run)
    run.set_defaults(func=cmd_run)

    status = sub.add_parser("status", help="print counts and binding/draft state")
    _add_session_input_args(status)
    status.set_defaults(func=cmd_status)

    finish = sub.add_parser("finish", help="build and validate the canonical draft sheet")
    _add_session_input_args(finish)
    finish.set_defaults(func=cmd_finish)

    review = sub.add_parser("review", help="print draft digest metadata for external review")
    _add_session_input_args(review)
    review.set_defaults(func=cmd_review)

    confirm = sub.add_parser("confirm", help="final scratch confirmation by exact draft digest")
    _add_session_input_args(confirm)
    confirm.add_argument("--sheet-sha256", required=True)
    confirm.set_defaults(func=cmd_confirm)

    handoff = sub.add_parser("handoff", help="print manual I1 handoff instructions (never executes them)")
    _add_session_input_args(handoff)
    handoff.set_defaults(func=cmd_handoff)

    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
