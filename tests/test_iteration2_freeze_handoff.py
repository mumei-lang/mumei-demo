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

BENCHMARK = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json"

# declared placeholder executor pin — schema-shaped machinery fixture only,
# never a real measurement executor binding
PINNED_EXECUTOR = {
    "mode": "pinned_binary",
    "source_commit": "a" * 40,
    "binary_sha256": "a" * 64,
    "version": "mumei-v0",
}
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"


def generate_workspace(tmp_path, provider=None) -> Path:
    cases = json.loads(BENCHMARK.read_text())["cases"]
    ws = tmp_path / "ws"
    result = gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        provider or gr.TemplateMockProvider(), {"seed": 0, "temperature": 0}, ws,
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

def load_round2_report():
    """Round-3 consistent input: the real iteration-1 report extended with
    synthetic PY05-D01/PY06-D01 and round-4 PY07-D01/PY08-D01/TS04-D01 FA rows
    (proven/proven shape) — mirrors what the re-measured 228-case baseline will
    carry. Candidate coverage (41 rows)
    and plan rows must match exactly, so handoff tests cannot pair the
    pre-extension 26-row report with round-3 candidates."""
    import copy
    report, data, problems = fz.load_iteration1_report(REAL_REPORT)
    assert problems == []
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "TS03-D09"][0])
    for cid in ("PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01"):
        for run in (1, 2, 3):
            row = copy.deepcopy(template)
            row["id"] = cid
            row["run"] = run
            row["baseline_is_false_acceptance"] = True
            row["baseline_is_correct_behavior"] = False
            report["rows"].append(row)
    # round-6 corpus is uniform 15x5=75 rows (#697) — synthesize fixture rows
    # for every corpus row the iteration-1 report never carried (run4/run5 and
    # the rows outside the iteration-1 envelope). machinery fixtures, never
    # measurement data.
    import scripts.generate_iteration2_candidates as gen
    present = {(r["id"], r["run"]) for r in report["rows"]}
    for cid, run in gen.CORPUS_ROWS:
        if (cid, run) in present:
            continue
        # copy the defect's own nearest existing row — cohort flags are
        # per-defect properties, never uniform template stamps
        source = next((r for r in report["rows"] if r["id"] == cid), template)
        row = copy.deepcopy(source)
        row["id"] = cid
        row["run"] = run
        report["rows"].append(row)
    return report, data


def test_positive_handoff_validates_and_freeze_plan_valid(tmp_path):
    ws = generate_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    pin = result["pin"]
    assert pin["policy_id"] == gr.POLICY_ID
    # pipeline-passed rehearsal candidates are producer_declared — the class
    # marks the uniform-blind pipeline path, never "real LLM"; the rehearsal
    # evidence class lives in the report/bundle synthetic boolean instead
    assert pin["provenance_class"] == "producer_declared"
    report, data = load_round2_report()
    plan, problems = fz.build_plan(report, data, REF, pin, candidate_manifest_bytes=result["manifest_bytes"], executor_identity=dict(PINNED_EXECUTOR))
    assert problems == []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    # plan policy binding comes from the validated policy document, never hardcoded
    assert plan["candidate_generation"]["policy_id"] == gr.POLICY_ID
    assert plan["candidate_generation"]["provenance"]["class"] == "producer_declared"
    assert plan["candidate_generation"]["policy_document"] is not None
    # rehearsal can now proceed to a pinned_binary executor — coherence holds


def test_no_hardcoded_policy_v1_regression(tmp_path):
    """The freeze generator must never resurrect the hardcoded v1 policy id."""
    ws = generate_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    report, data = load_round2_report()
    plan, problems = fz.build_plan(report, data, REF, result["pin"], candidate_manifest_bytes=result["manifest_bytes"], executor_identity=dict(PINNED_EXECUTOR))
    assert problems == []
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
    doc["provenance"]["class"] = "synthetic"  # hand-authored fixture class inside a producer_declared pipeline handoff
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
        cases, BENCHMARK.read_bytes(),
        gr.TemplateMockProvider(), {"seed": 0, "temperature": 0}, ws,
    )
    assert result["status"] == "incomplete"
    assert any("non-empty" in r for r in result["rejections"])


def test_positive_explicit_overwrite_cleans(tmp_path):
    ws = generate_workspace(tmp_path)
    stale = ws / "stale_draft.json"
    stale.write_text("{}")
    cases = json.loads(BENCHMARK.read_text())["cases"]
    result = gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        gr.TemplateMockProvider(), {"seed": 0, "temperature": 0}, ws, overwrite=True,
    )
    assert result["status"] == "completed"
    assert not stale.exists()


# ---------------------------------------------------------------------------
# mechanical metadata rendering: LLM never controls schema/provenance/policy
# ---------------------------------------------------------------------------

class WrongMetadataProvider(gr.MockProvider):
    """LLM output claiming wrong metadata — adoption decision must rest on
    contract fields alone; the runner mechanically re-renders the metadata."""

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
    assert candidate["provenance"]["class"] == "producer_declared"  # machine-decided from the pipeline path, never the LLM's claim
    # and the full handoff chain still validates — metadata lies had no effect
    _, problems = validate_handoff(ws)
    assert problems == []


class InvalidContractProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        return json.dumps({"atom": "", "params": [], "types": {}, "struct_defs": [], "requires": "", "ensures": ""})


def test_invalid_contract_fields_rejected_despite_valid_metadata(tmp_path):
    cases = json.loads(BENCHMARK.read_text())["cases"]
    result = gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        InvalidContractProvider(), {"seed": 0, "temperature": 0}, tmp_path / "ws2",
    )
    assert result["status"] == "incomplete"
    assert any("contract validation" in r for r in result["rejections"])


def test_negative_sibling_prefix_traversal_rejected(tmp_path):
    """String-prefix guards are bypassable: workspace `/tmp/w` vs sibling
    `/tmp/w2` shares the prefix. The guard must be structural, so a reference
    escaping into a prefix-sharing sibling directory fails closed."""
    ws = generate_workspace(tmp_path)
    # construct a sibling directory whose name extends the workspace name
    sibling = ws.parent / (ws.name + "2")
    sibling.mkdir(exist_ok=True)
    escapee = sibling / "policy.json"
    escapee.write_text("{}")
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    depth = len(handoff["policy_document"]["reference"][len("artifact://"):].split("/"))
    handoff["policy_document"]["reference"] = "artifact://" + "/".join([".."] * depth + [ws.name + "2", "policy.json"])
    handoff_path.write_text(json.dumps(handoff))
    _, problems = validate_handoff(ws)
    assert problems, "sibling-prefix traversal must fail closed"
    assert any("escapes the workspace" in p or "missing" in p for p in problems)


# ---------------------------------------------------------------------------
# refusal-aware exact coverage — freeze integration regression tests
# ---------------------------------------------------------------------------

def generate_refusal_workspace(tmp_path, key=("TS03-D09", 1)) -> Path:
    """Generation workspace with one model-refused row — synthetic mock only."""

    class RefusingProvider(gr.TemplateMockProvider):
        def complete(self, prompt: str, decode_parameters: dict) -> str:
            cid, run = key
            if cid in prompt and f'"run": {run}' in prompt:
                return "FAIL"
            return super().complete(prompt, decode_parameters)

    return generate_workspace(tmp_path, provider=RefusingProvider())


def test_refusal_freeze_positive_union_coverage(tmp_path):
    """Refusal-aware coverage: adopted ∪ refused = plan rows exactly. Freeze
    passes with one refused row; the plan embeds the refused key accounting."""
    ws = generate_refusal_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    report, data = load_round2_report()
    plan, problems = fz.build_plan(
        report, data, REF, result["pin"],
        candidate_manifest_bytes=result["manifest_bytes"],
        refusals_bytes=result["refusals_bytes"],
        executor_identity=dict(PINNED_EXECUTOR),
    )
    assert problems == []
    assert plan["candidate_generation"]["refused_rows"] == ["TS03-D09/run1"]
    assert plan["candidate_generation"]["refusals"]["reference"] == "artifact://candidates/refusals.json"
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []


def test_refusal_missing_bytes_fail_closed(tmp_path):
    """Coverage without the refusals bytes: a workspace with refusals cannot
    freeze when the caller omits the refusals artifact — fail closed, never
    silently reconciled."""
    ws = generate_refusal_workspace(tmp_path)
    result, problems = validate_handoff(ws)
    assert problems == []
    report, data = load_round2_report()
    plan, problems = fz.build_plan(
        report, data, REF, result["pin"],
        candidate_manifest_bytes=result["manifest_bytes"],
        executor_identity=dict(PINNED_EXECUTOR),
    )
    assert plan is None
    assert any("coverage mismatch" in p for p in problems)


def test_refusals_artifact_deleted_fail_closed(tmp_path):
    ws = generate_refusal_workspace(tmp_path)
    (ws / "candidates" / "refusals.json").unlink()
    result, problems = validate_handoff(ws)
    assert result is None
    assert any("refusals bytes missing" in p for p in problems)


def test_refusals_digest_tamper_fail_closed(tmp_path):
    ws = generate_refusal_workspace(tmp_path)
    path = ws / "candidates" / "refusals.json"
    doc = json.loads(path.read_text())
    doc["entries"][0]["byte_count"] = 999
    path.write_text(json.dumps(doc, sort_keys=True, separators=(",", ":")))
    result, problems = validate_handoff(ws)
    assert result is None
    assert any("refusals digest mismatch" in p for p in problems)


def test_adopted_refused_overlap_rejected(tmp_path):
    """A row both adopted and refused violates disjoint accounting — craft the
    overlap directly; handoff validation must fail closed."""
    ws = generate_refusal_workspace(tmp_path)
    # craft overlap: add an adopted row key into the refusals artifact and
    # re-pin the handoff honestly (correct digests, wrong accounting)
    path = ws / "candidates" / "refusals.json"
    doc = json.loads(path.read_text())
    doc["entries"].append({
        "cohort_key": {"id": "GO03-D06", "run": 1},
        "fail_bytes_sha256": hashlib.sha256(b"FAIL").hexdigest(),
        "byte_count": 4,
        "rejection_record": "model declared FAIL — model-refusal rejection under the prompt escape hatch, not a parse failure",
    })
    raw = json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
    path.write_bytes(raw)
    handoff_path = ws / "freeze_handoff.json"
    handoff = json.loads(handoff_path.read_text())
    handoff["refusals"]["sha256"] = hashlib.sha256(raw).hexdigest()
    handoff["refusals"]["byte_count"] = len(raw)
    handoff_path.write_text(json.dumps(handoff, sort_keys=True, separators=(",", ":")))
    result, problems = validate_handoff(ws)
    assert result is None
    assert any("both adopted and refused" in p for p in problems)
