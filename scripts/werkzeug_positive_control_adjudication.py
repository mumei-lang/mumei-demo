#!/usr/bin/env python3
"""Werkzeug positive-control adjudication workflow target module.

This module reads only the pinned, merged measurement evidence under
``proofs/oss_positive_control_werkzeug_multipart_limit``. It never re-runs the
audit, never executes target code, and never manufactures human judgment.
Generated packets and templates are derived artifacts outside the closed
pre-registered artifact root; the closed root is never modified.

All shared mechanics live in ``positive_control_adjudication_common`` — this
module supplies the Werkzeug target configuration and delegates. Unlike
Starlette, the Werkzeug preregistration is self-contained with no amendment
document, so the adjudication template shape omits the ``amendment`` key
entirely rather than mislabeling the preregistration as one.

Boundary: packet generation, schema validation, and closeout reporting are
operational evidence-handling only. They do not establish detection success,
defect truth, exploitability, correctness, adequacy, or production acceptance.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import positive_control_adjudication_common as _common

SCHEMA_PACKET = "mumei-demo.werkzeug-positive-control-adjudication-packet/v0"
SCHEMA_ADJUDICATION = "mumei-demo.werkzeug-positive-control-adjudication/v0"
COHORT = "werkzeug-multipart-limit-positive-control-2026-12-12"
EVIDENCE_ROOT = Path("proofs/oss_positive_control_werkzeug_multipart_limit")
RUN_IDS = ("werkzeug_multipart_vulnerable", "werkzeug_multipart_patched")

PACKET_BOUNDARY = (
    "human-review packet derived deterministically from pinned measurement evidence; "
    "machine findings are not confirmed true positives; operational bucket assignments are "
    "deterministic pre-adjudication classifications, not human truth; this packet does not "
    "establish detection success or failure, defect truth, exploitability, correctness, "
    "adequacy, or production acceptance"
)
ADJUDICATION_BOUNDARY = (
    "independent human adjudication record for the pinned Werkzeug positive-control cohort; "
    "valid only when the adjudicator is a real independent human who did not produce the machine "
    "output, did not select the target, and did not author the pinned audit implementation; "
    "decisions classify machine findings under the pre-registered taxonomy and are never "
    "correctness, adequacy, production-acceptance, or complete-noise-surface evidence"
)
CLOSEOUT_BOUNDARY = (
    "closeout status recomputation over pinned bytes only; detection state remains a "
    "machine-surface endpoint and human adjudication remains the only path to any confirmed "
    "classification; nothing here is correctness, adequacy, exploitability, or production acceptance evidence"
)

DECISION_VOCABULARY = _common.DECISION_VOCABULARY
CANDIDATE_DECISIONS = _common.CANDIDATE_DECISIONS
NON_CANDIDATE_DECISIONS = _common.NON_CANDIDATE_DECISIONS
REQUIRED_SCOPE_BUCKETS = _common.REQUIRED_SCOPE_BUCKETS
FORBIDDEN_ADJUDICATOR_TOKENS = _common.FORBIDDEN_ADJUDICATOR_TOKENS
FORBIDDEN_ADJUDICATOR_SUBSTRINGS = _common.FORBIDDEN_ADJUDICATOR_SUBSTRINGS
SHA256_RE = _common.SHA256_RE
ISO_UTC_RE = _common.ISO_UTC_RE
TEMPLATE_ROW_KEYS = _common.TEMPLATE_ROW_KEYS
INDEPENDENCE_KEYS = _common.INDEPENDENCE_KEYS
SNIPPET_CONTEXT_LINES = _common.SNIPPET_CONTEXT_LINES

# Self-contained preregistration: no amendment document exists for this cohort,
# so the exact top-level key set omits `amendment` rather than referencing one.
TEMPLATE_TOP_KEYS = {
    "schema",
    "cohort",
    "target_manifest_sha256",
    "triage_verdicts_sha256",
    "adjudicator",
    "adjudicated_at_utc",
    "independence_declarations",
    "conflict_of_interest",
    "boundary",
    "rows",
}

CONFIG = _common.TargetConfig(
    schema_packet=SCHEMA_PACKET,
    schema_adjudication=SCHEMA_ADJUDICATION,
    cohort=COHORT,
    amendment_doc=None,
    run_ids=RUN_IDS,
    vulnerable_run_id="werkzeug_multipart_vulnerable",
    input_rel_paths=(
        ("vulnerable", "inputs/vulnerable/werkzeug/sansio/multipart.py"),
        ("vulnerable", "inputs/vulnerable/werkzeug/formparser.py"),
        ("patched", "inputs/patched/werkzeug/sansio/multipart.py"),
        ("patched", "inputs/patched/werkzeug/formparser.py"),
    ),
    packet_boundary=PACKET_BOUNDARY,
    adjudication_boundary=ADJUDICATION_BOUNDARY,
)

sha256_bytes = _common.sha256_bytes
sha256_file = _common.sha256_file
valid_iso_utc_timestamp = _common.valid_iso_utc_timestamp
path_has_symlink_component = _common.path_has_symlink_component
output_containment_problems = _common.output_containment_problems
canonical_bytes = _common.canonical_bytes
strict_object = _common.strict_object
strict_loads = _common.strict_loads
strict_load = _common.strict_load
strict_load_pinned = _common.strict_load_pinned
read_pinned_input_bytes = _common.read_pinned_input_bytes
sha256_pinned_file = _common.sha256_pinned_file
pinned_input_read_problems = _common.pinned_input_read_problems
snippet_for = _common.snippet_for
adjudication_scope = _common.adjudication_scope
adjudicator_is_automated = _common.adjudicator_is_automated
adjudication_completeness = _common.adjudication_completeness


def triage_shape_problems(triage: Any) -> list[str]:
    return _common.triage_shape_problems(triage)


def evidence_paths(evidence_root: Path) -> dict[str, Path]:
    return _common.evidence_paths(CONFIG, evidence_root)


def verify_input_pins(evidence_root: Path) -> list[str]:
    return _common.verify_input_pins(CONFIG, evidence_root)


def input_file_rows(evidence_root: Path) -> list[dict[str, Any]]:
    return _common.input_file_rows(CONFIG, evidence_root)


def artifact_rel_source_path(source_file: str) -> str | None:
    return _common.artifact_rel_source_path(CONFIG, source_file)


def derive_packet_rows(evidence_root: Path) -> list[dict[str, Any]]:
    return _common.derive_packet_rows(CONFIG, evidence_root)


def build_packet(evidence_root: Path) -> dict[str, Any]:
    return _common.build_packet(CONFIG, evidence_root)


def build_empty_template(evidence_root: Path) -> dict[str, Any]:
    return _common.build_empty_template(CONFIG, evidence_root)


def validate_adjudication_document(doc: Any, evidence_root: Path) -> list[str]:
    return _common.validate_adjudication_document(CONFIG, TEMPLATE_TOP_KEYS, doc, evidence_root)
