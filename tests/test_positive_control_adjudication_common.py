"""Shared positive-control adjudication mechanics: extraction integrity pins.

These tests pin the byte-identical extraction proof (PR-W1): packet/template
regeneration digests must match the exact pre-extraction bytes, and the
Starlette target module must delegate every shared mechanic to
``positive_control_adjudication_common`` rather than duplicating
security-relevant logic.
"""

from __future__ import annotations

import hashlib
import inspect
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import positive_control_adjudication_common as common  # noqa: E402
import starlette_positive_control_adjudication as adj  # noqa: E402

EVIDENCE = ROOT / "proofs/oss_positive_control_starlette_form_limit"

# Exact byte pins captured before the shared-mechanics extraction; regeneration
# after the extraction must reproduce them bit for bit.
PINNED_PACKET_SHA256 = "b8d0f747c52569a64fabab9cc7acb363f32e11fcc791e3424324f00b386e0cae"
PINNED_PACKET_BYTES = 112252
PINNED_TEMPLATE_SHA256 = "02e8b71fba3dc72a55e3964f3f4e98eb2ba78bc2c87944d378dd548e0280784b"
PINNED_TEMPLATE_BYTES = 12039

GENERIC_HELPERS = [
    "sha256_bytes",
    "sha256_file",
    "valid_iso_utc_timestamp",
    "path_has_symlink_component",
    "output_containment_problems",
    "canonical_bytes",
    "strict_object",
    "strict_loads",
    "strict_load",
    "snippet_for",
    "adjudication_scope",
    "adjudicator_is_automated",
    "adjudication_completeness",
]

CONFIG_DELEGATES = [
    "evidence_paths",
    "verify_input_pins",
    "input_file_rows",
    "artifact_rel_source_path",
    "derive_packet_rows",
    "build_packet",
    "build_empty_template",
    "validate_adjudication_document",
]


def test_regenerated_packet_matches_pre_extraction_bytes():
    raw = adj.canonical_bytes(adj.build_packet(EVIDENCE))
    assert len(raw) == PINNED_PACKET_BYTES
    assert hashlib.sha256(raw).hexdigest() == PINNED_PACKET_SHA256


def test_regenerated_template_matches_pre_extraction_bytes():
    raw = adj.canonical_bytes(adj.build_empty_template(EVIDENCE))
    assert len(raw) == PINNED_TEMPLATE_BYTES
    assert hashlib.sha256(raw).hexdigest() == PINNED_TEMPLATE_SHA256


def test_generic_helpers_are_common_module_objects():
    for name in GENERIC_HELPERS:
        assert getattr(adj, name) is getattr(common, name), f"{name} is not the shared implementation"


def test_security_constants_are_common_module_objects():
    for name in (
        "DECISION_VOCABULARY",
        "CANDIDATE_DECISIONS",
        "NON_CANDIDATE_DECISIONS",
        "REQUIRED_SCOPE_BUCKETS",
        "FORBIDDEN_ADJUDICATOR_TOKENS",
        "FORBIDDEN_ADJUDICATOR_SUBSTRINGS",
        "TEMPLATE_ROW_KEYS",
        "INDEPENDENCE_KEYS",
    ):
        assert getattr(adj, name) is getattr(common, name), f"{name} duplicated in the target module"


def test_config_delegating_functions_call_common_implementations():
    """Each config-delegating wrapper must forward to the shared implementation
    (no security-validation logic body re-implemented in the target module)."""
    for name in CONFIG_DELEGATES:
        wrapper = getattr(adj, name)
        source = inspect.getsource(wrapper)
        assert "_common." in source, f"{name} does not delegate to the shared module"
        assert len(source.splitlines()) <= 4, f"{name} re-implements logic instead of delegating"


def test_starlette_module_defines_no_security_logic_functions():
    source = inspect.getsource(adj)
    for forbidden_def in (
        "def adjudicator_is_automated",
        "def canonical_bytes",
        "def strict_loads",
        "def output_containment_problems",
        "def snippet_for",
        "def adjudication_scope",
        "def adjudication_completeness",
    ):
        assert forbidden_def not in source, f"{forbidden_def} duplicated in the target module"


def test_common_module_is_target_neutral():
    source = inspect.getsource(common)
    for target_literal in ("starlette", "werkzeug", "formparsers", "multipart"):
        assert target_literal not in source.casefold(), f"common module hard-codes target literal {target_literal!r}"


def test_target_config_run_side_mapping():
    assert adj.CONFIG.run_side("starlette_form_vulnerable") == "vulnerable"
    assert adj.CONFIG.run_side("starlette_form_patched") == "patched"


def test_target_config_carries_starlette_literals():
    cfg = adj.CONFIG
    assert cfg.schema_packet == adj.SCHEMA_PACKET
    assert cfg.schema_adjudication == adj.SCHEMA_ADJUDICATION
    assert cfg.cohort == adj.COHORT
    assert cfg.amendment_doc == adj.AMENDMENT_DOC
    assert cfg.run_ids == adj.RUN_IDS
    assert cfg.vulnerable_run_id == "starlette_form_vulnerable"
    assert cfg.input_subdir == "starlette"
    assert len(cfg.input_rel_paths) == 4
    assert cfg.packet_boundary == adj.PACKET_BOUNDARY
    assert cfg.adjudication_boundary == adj.ADJUDICATION_BOUNDARY


def test_config_actually_flows_into_packet_schema():
    """Nonvacuity: a mutated config must change packet bytes — proves the schema
    literal reaches the output through the config, not a hard-coded constant."""
    cfg = common.TargetConfig(
        schema_packet="mumei-demo.mutation-control-packet/v0",
        schema_adjudication=adj.SCHEMA_ADJUDICATION,
        cohort=adj.COHORT,
        amendment_doc=adj.AMENDMENT_DOC,
        run_ids=adj.RUN_IDS,
        vulnerable_run_id="starlette_form_vulnerable",
        input_rel_paths=adj.CONFIG.input_rel_paths,
        input_subdir="starlette",
        packet_boundary=adj.PACKET_BOUNDARY,
        adjudication_boundary=adj.ADJUDICATION_BOUNDARY,
    )
    mutated = common.canonical_bytes(common.build_packet(cfg, EVIDENCE))
    baseline = common.canonical_bytes(common.build_packet(adj.CONFIG, EVIDENCE))
    assert mutated != baseline
    assert hashlib.sha256(mutated).hexdigest() != PINNED_PACKET_SHA256
    assert b"mutation-control-packet" in mutated


def test_config_actually_flows_into_validation_schema_check():
    doc = adj.build_empty_template(EVIDENCE)
    doc["adjudicator"] = None
    assert adj.validate_adjudication_document(doc, EVIDENCE) == []
    cfg = common.TargetConfig(
        schema_packet=adj.SCHEMA_PACKET,
        schema_adjudication="mumei-demo.mutation-control-adjudication/v0",
        cohort=adj.COHORT,
        amendment_doc=adj.AMENDMENT_DOC,
        run_ids=adj.RUN_IDS,
        vulnerable_run_id="starlette_form_vulnerable",
        input_rel_paths=adj.CONFIG.input_rel_paths,
        input_subdir="starlette",
        packet_boundary=adj.PACKET_BOUNDARY,
        adjudication_boundary=adj.ADJUDICATION_BOUNDARY,
    )
    problems = common.validate_adjudication_document(cfg, adj.TEMPLATE_TOP_KEYS, doc, EVIDENCE)
    assert "schema mismatch" in problems


def test_template_top_keys_without_amendment_accepted_by_common():
    """Per-target amendment-key absence: a key set without `amendment` validates
    a document that omits it (the werkzeug shape decision), fail-closed both ways."""
    keys_without = set(adj.TEMPLATE_TOP_KEYS) - {"amendment"}
    doc = adj.build_empty_template(EVIDENCE)
    del doc["amendment"]
    problems = common.validate_adjudication_document(adj.CONFIG, keys_without, doc, EVIDENCE)
    assert "amendment reference mismatch" not in problems
    assert not any("top-level key set" in p for p in problems)
    doc_with = adj.build_empty_template(EVIDENCE)
    problems_with = common.validate_adjudication_document(adj.CONFIG, keys_without, doc_with, EVIDENCE)
    assert any("top-level key set mismatch" in p for p in problems_with)


def test_audit_filenames_derive_from_run_ids():
    paths = adj.evidence_paths(EVIDENCE)
    assert paths["audit_vulnerable"].name == "starlette_form_vulnerable.audit.json"
    assert paths["audit_patched"].name == "starlette_form_patched.audit.json"


def test_pseudonym_guard_intact_in_shared_implementation():
    assert common.adjudicator_is_automated("automated-reviewer-1")
    assert common.adjudicator_is_automated("devin-bot")
    assert common.adjudicator_is_automated("some-llm-judge")
    assert not common.adjudicator_is_automated("reviewer-alpha-7")
    assert adj.adjudicator_is_automated is common.adjudicator_is_automated


def test_strict_json_boundary_intact():
    import pytest

    with pytest.raises(ValueError):
        common.strict_loads(b'{"a": 1, "a": 2}')
    with pytest.raises(ValueError):
        common.strict_loads(b'{"a": NaN}')


def test_output_containment_intact(tmp_path):
    inside = EVIDENCE / "packet.json"
    problems = common.output_containment_problems(inside, EVIDENCE)
    assert any("inside the closed evidence root" in p for p in problems)
    clean = tmp_path / "out" / "packet.json"
    assert common.output_containment_problems(clean, EVIDENCE) == []
