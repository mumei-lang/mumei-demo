"""Regression tests for the migration-recommendation gate validator."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from validate_migration_recommendation_gate import validate_gate_instance  # noqa: E402

INSTANCE = ROOT / "templates" / "payment-ledger-starter" / "migration-recommendation-gate.json"


def load() -> dict:
    return json.loads(INSTANCE.read_text())


def mutate(doc: dict, path: list, value) -> dict:
    out = json.loads(json.dumps(doc))
    node = out
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return out


def test_committed_instance_conformant():
    assert validate_gate_instance(load()) == []


def test_round2_tier_is_t_alloc():
    assert load()["tier"] == "T-alloc"


def test_round_manifest_digests_match_committed_evidence():
    import hashlib

    doc = load()
    for rnd, expected_path in (
        (doc["evidence_rounds"][0], "evidence/iteration2/round1/ROUND_MANIFEST.json"),
        (doc["evidence_rounds"][1], "evidence/iteration2/round2/ROUND_MANIFEST.json"),
    ):
        digest = hashlib.sha256((ROOT / expected_path).read_bytes()).hexdigest()
        assert rnd["round_manifest_sha256"] == digest, (
            f"{rnd['round_id']}: gate pin diverges from committed round manifest — "
            "evidence tampering or stale pin, never silently accept"
        )


def test_missing_key_fails_closed():
    doc = load()
    del doc["tier"]
    assert any("exact keys" in p for p in validate_gate_instance(doc))


def test_extra_key_fails_closed():
    doc = mutate(load(), ["extra_nefarious"], True)
    assert any("exact keys" in p for p in validate_gate_instance(doc))


@pytest.mark.parametrize("tier", ["t-alloc", "T-ALLOC", "approved", ""])
def test_tier_vocabulary_exact(tier):
    doc = mutate(load(), ["tier"], tier)
    assert validate_gate_instance(doc), f"tier {tier!r} must never validate"


def test_unverified_round_never_gates():
    doc = mutate(load(), ["evidence_rounds", 1, "consumer_verified"], False)
    assert any("consumer_verified" in p for p in validate_gate_instance(doc))
    doc2 = mutate(load(), ["evidence_rounds", 1, "consumer_verified"], "yes")
    assert any("consumer_verified" in p for p in validate_gate_instance(doc2))


def test_t_alloc_incoherent_with_regression_rows():
    doc = mutate(load(), ["evidence_rounds", 1, "outcome_distribution", "regression"], 1)
    assert any("incoherent" in p and "regression" in p for p in validate_gate_instance(doc))


def test_t_alloc_incoherent_without_resolution_measurement():
    doc = mutate(load(), ["evidence_rounds", 1, "outcome_distribution", "false_acceptance_resolution"], 0)
    assert any("incoherent" in p for p in validate_gate_instance(doc))


def test_t_caution_coherent_with_regressions():
    doc = mutate(load(), ["evidence_rounds", 1, "outcome_distribution", "regression"], 2)
    doc["tier"] = "T-caution"
    assert validate_gate_instance(doc) == []


def test_null_outcome_means_unmeasurable_not_zero():
    doc = load()
    r1 = doc["evidence_rounds"][0]["outcome_distribution"]
    assert r1["false_acceptance_resolution"] is None
    assert r1["generation_refused"] is None
    assert r1["regression"] == 5  # zero-distinct-from-null: regression was measured


def test_malformed_digests_fail_closed():
    doc = mutate(load(), ["evidence_rounds", 1, "round_manifest_sha256"], "0" * 63)
    assert validate_gate_instance(doc)
    doc = mutate(load(), ["evidence_rounds", 1, "round_manifest_sha256"], "Z" * 64)
    assert validate_gate_instance(doc)
    doc = mutate(load(), ["evidence_rounds", 1, "machinery_revision"], "abc")
    assert validate_gate_instance(doc)


def test_outcome_types_strict():
    doc = mutate(load(), ["evidence_rounds", 1, "outcome_distribution", "regression"], True)
    assert any("regression" in p for p in validate_gate_instance(doc))
    doc = mutate(load(), ["evidence_rounds", 1, "outcome_distribution", "rows_measured"], "20")
    assert validate_gate_instance(doc)


def test_round_keys_exact():
    doc = mutate(load(), ["evidence_rounds", 1, "extra_field"], 1)
    assert any("exact keys" in p for p in validate_gate_instance(doc))


# --- I3: pin tamper fail-closed via evidence cross-check ---


def test_committed_instance_passes_evidence_crosscheck():
    assert validate_gate_instance(load(), evidence_root=ROOT) == []


def test_pin_tamper_valid_hex_wrong_digest_fails_closed():
    # a tampered pin that is still well-formed hex must be caught by the
    # byte-level cross-check, never by shape validation alone
    doc = mutate(load(), ["evidence_rounds", 1, "round_manifest_sha256"], "0" * 64)
    problems = validate_gate_instance(doc, evidence_root=ROOT)
    assert any("pin diverges" in p for p in problems)


def test_pin_tamper_without_crosscheck_is_blind():
    # documents exactly why the cross-check exists: shape validation alone
    # cannot detect a well-formed but wrong pin
    doc = mutate(load(), ["evidence_rounds", 1, "round_manifest_sha256"], "0" * 64)
    assert validate_gate_instance(doc) == []


def test_tampered_evidence_bytes_fail_closed(tmp_path):
    import shutil

    shutil.copytree(ROOT / "evidence", tmp_path / "evidence")
    manifest = tmp_path / "evidence" / "iteration2" / "round2" / "ROUND_MANIFEST.json"
    manifest.write_bytes(manifest.read_bytes() + b" ")
    problems = validate_gate_instance(load(), evidence_root=tmp_path)
    assert any("pin diverges" in p for p in problems)


def test_missing_evidence_file_fails_closed(tmp_path):
    problems = validate_gate_instance(load(), evidence_root=tmp_path)
    assert any("unreadable" in p for p in problems)


# --- I3: stale-evidence detection degrades to T-manual ---

CURRENT_REVISION = "53fa2d9d015d00f1fc0609c843c30b6fe6e48a97"  # round-2 machinery revision


def test_current_revision_matching_passes():
    assert validate_gate_instance(load(), current_machinery_revision=CURRENT_REVISION) == []


def test_stale_evidence_t_alloc_rejected():
    doc = load()
    problems = validate_gate_instance(doc, current_machinery_revision="f" * 40)
    assert any("stale evidence" in p and "T-alloc" in p for p in problems)


def test_stale_evidence_t_caution_rejected():
    doc = mutate(load(), ["tier"], "T-caution")
    problems = validate_gate_instance(doc, current_machinery_revision="f" * 40)
    assert any("stale evidence" in p for p in problems)


def test_stale_evidence_t_manual_coherent():
    doc = mutate(load(), ["tier"], "T-manual")
    assert validate_gate_instance(doc, current_machinery_revision="f" * 40) == []


def test_stale_check_absent_without_current_revision():
    # no current revision supplied → no stale detection, validator stays blind by design
    assert validate_gate_instance(load()) == []


# --- I3: supersession handling ---


def test_self_supersession_incoherent():
    doc = mutate(load(), ["supersedes"], load()["gate_instance_id"])
    assert any("self-supersession" in p for p in validate_gate_instance(doc))


def test_superseding_instance_validates():
    doc = load()
    doc["supersedes"] = doc["gate_instance_id"]
    doc["gate_instance_id"] = "payment-ledger-gate-2026-12-05-round2-corrected"
    assert validate_gate_instance(doc) == []


def test_supersedes_null_in_first_instance():
    assert load()["supersedes"] is None
