"""Negative-heavy tests for the generation freeze handoff binding lane.

The handoff is the only supported real-freeze input path: the freeze generator
re-validates every digest/reference against raw workspace artifact bytes and
binds candidate/policy/plan provenance fail-closed. All fixtures are synthetic
— mock generation only, never a real LLM, never real candidates, never a real
freeze execution.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_iteration2_candidates as gr  # noqa: E402
import generate_iteration2_freeze_plan as fz  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

BENCHMARK = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark.json"
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"


def generate_workspace(tmp_path, provider=None) -> Path:
    cases = json.loads(BENCHMARK.read_text())["cases"]
    ws = tmp_path / "ws"
    result = gr.run_generation(
        cases, str(BENCHMARK), hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(),
        provider or gr.TemplateMockProvider(), {"seed": 0, "temperature": "0"}, ws,
    )
    assert result["status"] == "completed", result
    return ws


def validate_handoff(ws: Path):
    return fz.load_and_validate_freeze_handoff(ws / "freeze_handoff.json")


def mutate_json(path: Path, mutator) -> None:
    doc = json.loads(path.read_text())
    mutator(doc)
    path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))


# ---------------------------------------------------------------------------
# positive: honest synthetic rehearsal validates end-to-end
# ---------------------------------------------------------------------------

def test_positive_handoff_validates_and_freeze_plan_valid(tmp_path):
    ws = generate_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    pin = result["pin"]
    assert pin["policy_id"] == gr.POLICY_ID
    assert pin["provenance_class"] == "synthetic"  # mock mode is honestly synthetic
    report, data, _ = fz.load_iteration1_report(REAL_REPORT)
    plan, problems = fz.build_plan(report, data, REF, pin, candidate_manifest_bytes=result["manifest_bytes"])
    assert problems == []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    # plan policy binding comes from the validated policy document, never hardcoded
    assert plan["candidate_generation"]["policy_id"] == gr.POLICY_ID
    assert plan["candidate_generation"]["provenance"]["class"] == "synthetic"
    assert plan["candidate_generation"]["policy_document"] is not None


def test_no_hardcoded_policy_v1_regression(tmp_path):
    """The freeze generator must never resurrect the hardcoded v1 policy id."""
    ws = generate_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    report, data, _ = fz.load_iteration1_report(REAL_REPORT)
    plan, _ = fz.build_plan(report, data, REF, result["pin"], candidate_manifest_bytes=result["manifest_bytes"])
    assert plan["candidate_generation"]["policy_id"] != "iteration2-generation-policy-v1"
    assert plan["candidate_generation"]["policy_id"] == gr.POLICY_ID


def test_handoff_in_workspace_manifest_evidence_chain(tmp_path):
    ws = generate_workspace(tmp_path)
    evidence = json.loads((ws / "evidence.json").read_text())
    paths = {e["path"] for e in evidence["workspace_manifest"]}
    assert "freeze_handoff.json" in paths


# ---------------------------------------------------------------------------
# negative: digest/binding violations fail closed
# ---------------------------------------------------------------------------

def test_negative_policy_digest_mismatch(tmp_path):
    ws = generate_workspace(tmp_path)
    policy = json.loads((ws / "policy.json").read_text())
    policy["boundary"] = policy.get("boundary", "") + " "
    (ws / "policy.json").write_text(json.dumps(policy))
    _, problems = validate_handoff(ws)
    assert any("policy digest mismatch" in p for p in problems)


def test_negative_whitespace_only_policy_mutation_rejected(tmp_path):
    ws = generate_workspace(tmp_path)
    raw = (ws / "policy.json").read_bytes() + b"\n"
    (ws / "policy.json").write_bytes(raw)
    _, problems = validate_handoff(ws)
    assert any("policy digest mismatch" in p for p in problems)


def test_negative_manifest_digest_mismatch(tmp_path):
    ws = generate_workspace(tmp_path)
    (ws / "candidates" / "manifest.json").write_bytes((ws / "candidates" / "manifest.json").read_bytes() + b" ")
    _, problems = validate_handoff(ws)
    assert any("manifest digest mismatch" in p for p in problems)


def test_negative_candidate_artifact_digest_mismatch(tmp_path):
    ws = generate_workspace(tmp_path)
    target = ws / "candidates" / "GO03-D06" / "run1.json"
    doc = json.loads(target.read_text())
    doc["ensures"] = doc["ensures"] + " "
    target.write_text(json.dumps(doc))
    _, problems = validate_handoff(ws)
    assert any("digest mismatch" in p and "GO03-D06" in p for p in problems)


def test_negative_missing_candidate_artifact(tmp_path):
    ws = generate_workspace(tmp_path)
    (ws / "candidates" / "TS03-D09" / "run1.json").unlink()
    _, problems = validate_handoff(ws)
    assert any("artifact bytes missing" in p for p in problems)


def test_negative_candidate_policy_id_mismatch(tmp_path):
    ws = generate_workspace(tmp_path)
    target = ws / "candidates" / "GO03-D06" / "run1.json"
    doc = json.loads(target.read_text())
    doc["policy_id"] = "foreign-policy"
    target.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
    # re-pin the manifest entry so the digest check passes and the policy_id
    # binding is the isolated failure under test
    manifest_path = ws / "candidates" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    raw = target.read_bytes()
    for entry in manifest["entries"]:
        if entry["cohort_key"] == {"id": "GO03-D06", "run": 1}:
            entry["sha256"] = hashlib.sha256(raw).hexdigest()
            entry["byte_count"] = len(raw)
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    mraw = manifest_path.read_bytes()
    handoff["manifest_digest"] = hashlib.sha256(mraw).hexdigest()
    handoff["byte_count"] = len(mraw)
    handoff_path.write_text(json.dumps(handoff, sort_keys=True, separators=(",", ":")))
    _, problems = validate_handoff(ws)
    assert any("policy_id does not match" in p for p in problems)


def test_negative_candidate_provenance_mismatch_fails_closed(tmp_path):
    """synthetic rehearsal and producer_declared real-shaped candidates never mix."""
    ws = generate_workspace(tmp_path)
    target = ws / "candidates" / "GO03-D06" / "run1.json"
    doc = json.loads(target.read_text())
    doc["provenance"]["class"] = "producer_declared"
    target.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
    manifest_path = ws / "candidates" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    raw = target.read_bytes()
    for entry in manifest["entries"]:
        if entry["cohort_key"] == {"id": "GO03-D06", "run": 1}:
            entry["sha256"] = hashlib.sha256(raw).hexdigest()
            entry["byte_count"] = len(raw)
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, separators=(",", ":")))
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    mraw = manifest_path.read_bytes()
    handoff["manifest_digest"] = hashlib.sha256(mraw).hexdigest()
    handoff["byte_count"] = len(mraw)
    handoff_path.write_text(json.dumps(handoff, sort_keys=True, separators=(",", ":")))
    _, problems = validate_handoff(ws)
    assert any("provenance class does not match" in p for p in problems)


def test_negative_handoff_schema_invalid(tmp_path):
    ws = generate_workspace(tmp_path)
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    handoff["schema_version"] = "mumei-demo.wrong/v9"
    handoff_path.write_text(json.dumps(handoff))
    _, problems = validate_handoff(ws)
    assert any("schema_version" in p for p in problems)


def test_negative_handoff_extra_key_rejected(tmp_path):
    ws = generate_workspace(tmp_path)
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    handoff["verified"] = True  # overclaim keys are never part of the contract
    handoff_path.write_text(json.dumps(handoff))
    _, problems = validate_handoff(ws)
    assert any("exact keys" in p for p in problems)


def test_negative_handoff_reference_traversal_rejected(tmp_path):
    ws = generate_workspace(tmp_path)
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    handoff["manifest_reference"] = "artifact://../escape.json"
    handoff_path.write_text(json.dumps(handoff))
    _, problems = validate_handoff(ws)
    assert problems  # escapes workspace or missing — fail closed either way


# ---------------------------------------------------------------------------
# workspace hygiene
# ---------------------------------------------------------------------------

def test_negative_nonempty_workspace_rejected(tmp_path):
    ws = generate_workspace(tmp_path)
    cases = json.loads(BENCHMARK.read_text())["cases"]
    result = gr.run_generation(
        cases, str(BENCHMARK), hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(),
        gr.TemplateMockProvider(), {"seed": 0, "temperature": "0"}, ws,
    )
    assert result["status"] == "incomplete"
    assert any("non-empty" in r for r in result["rejections"])


def test_positive_explicit_overwrite_cleans(tmp_path):
    ws = generate_workspace(tmp_path)
    stale = ws / "stale_draft.json"
    stale.write_text("{}")
    cases = json.loads(BENCHMARK.read_text())["cases"]
    result = gr.run_generation(
        cases, str(BENCHMARK), hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(),
        gr.TemplateMockProvider(), {"seed": 0, "temperature": "0"}, ws, overwrite=True,
    )
    assert result["status"] == "completed"
    assert not stale.exists()


# ---------------------------------------------------------------------------
# mechanical metadata rendering: LLM never controls schema/provenance/policy
# ---------------------------------------------------------------------------

class WrongMetadataProvider(gr.MockProvider):
    """LLM output claiming wrong metadata — adoption decision must rest on
    contract fields alone; the runner mechanically re-renders the metadata."""

    provenance_class = "synthetic"

    def complete(self, prompt, decode_parameters):
        draft = json.loads(gr.TemplateMockProvider().complete(prompt, decode_parameters))
        draft["schema_version"] = "evil-override"
        draft["policy_id"] = "evil-policy"
        draft["provenance"] = {"class": "producer_declared", "trust_basis": "lies"}
        return json.dumps(draft)


def test_llm_wrong_metadata_overridden_contract_adopted(tmp_path):
    ws = generate_workspace(tmp_path, provider=WrongMetadataProvider())
    candidate = json.loads((ws / "candidates" / "GO03-D06" / "run1.json").read_text())
    assert candidate["schema_version"] == gr.CANDIDATE_SCHEMA
    assert candidate["policy_id"] == gr.POLICY_ID
    assert candidate["provenance"]["class"] == "synthetic"  # machine-decided from mock mode, never the LLM's claim
    # and the full handoff chain still validates — metadata lies had no effect
    _, problems = validate_handoff(ws)
    assert problems == []


class InvalidContractProvider(gr.MockProvider):
    provenance_class = "synthetic"

    def complete(self, prompt, decode_parameters):
        return json.dumps({"atom": "", "params": [], "types": {}, "struct_defs": [], "requires": "", "ensures": ""})


def test_invalid_contract_fields_rejected_despite_valid_metadata(tmp_path):
    cases = json.loads(BENCHMARK.read_text())["cases"]
    result = gr.run_generation(
        cases, str(BENCHMARK), hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(),
        InvalidContractProvider(), {"seed": 0, "temperature": "0"}, tmp_path / "ws2",
    )
    assert result["status"] == "incomplete"
    assert any("contract validation" in r for r in result["rejections"])
