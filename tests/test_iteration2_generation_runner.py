"""Negative-heavy tests for the iteration-2 candidate generation runner.

Every fixture is synthetic: mock providers only, never a real LLM, never real
candidates, never real measurement evidence.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import generate_iteration2_candidates as gr  # noqa: E402
import validate_iteration2_generation_evidence as ge  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

BENCHMARK = ROOT / "proofs" / "replacement_recheck" / "vendored" / "llm_contract_benchmark_round6_v2.json"


def load_cases():
    return json.loads(BENCHMARK.read_text())["cases"]


def run_tmp(tmp_path, provider=None, **kwargs):
    cases = load_cases()
    provider = provider or gr.TemplateMockProvider()
    return gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        provider, {"seed": 0, "temperature": 0}, tmp_path / "ws", **kwargs,
    )


def test_positive_completes_full_coverage(tmp_path):
    result = run_tmp(tmp_path)
    assert result["status"] == "completed", result
    assert result["rows"] == len(gr.CORPUS_ROWS)
    manifest = json.loads(Path(result["manifest"]).read_text())
    assert v2.validate_candidate_manifest(manifest) == []
    assert len(manifest["entries"]) == len(gr.CORPUS_ROWS)
    keys = {f"{e['cohort_key']['id']}/run{e['cohort_key']['run']}" for e in manifest["entries"]}
    assert keys == {f"{cid}/run{run}" for cid, run in gr.CORPUS_ROWS}


def test_references_deterministic_scheme(tmp_path):
    result = run_tmp(tmp_path)
    manifest = json.loads(Path(result["manifest"]).read_text())
    for entry in manifest["entries"]:
        key = entry["cohort_key"]
        assert entry["artifact_reference"] == f"artifact://candidates/{key['id']}/run{key['run']}.json"
        assert entry["artifact_reference"].startswith("artifact://")
        assert ".." not in entry["artifact_reference"]


def test_evidence_cross_validates_policy_digest(tmp_path):
    result = run_tmp(tmp_path)
    evidence = json.loads(Path(result["evidence"]).read_text())
    policy_bytes = Path(result["policy"]).read_bytes()
    assert evidence["policy_document"]["sha256"] == hashlib.sha256(policy_bytes).hexdigest()
    assert ge.validate_generation_evidence(evidence) == []
    # CLI cross-check: policy + evidence both pass together
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_generation_evidence.py"),
         "--policy", result["policy"], "--evidence", result["evidence"]],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout


def test_policy_document_self_validates(tmp_path):
    result = run_tmp(tmp_path)
    policy = json.loads(Path(result["policy"]).read_text())
    assert ge.validate_generation_policy(policy) == []
    assert policy["uniform_blind_declaration"] == ge.POLICY_UNIFORM_BLIND_DECLARATION


def test_workspace_manifest_paths_repo_relative(tmp_path):
    result = run_tmp(tmp_path)
    evidence = json.loads(Path(result["evidence"]).read_text())
    paths = [e["path"] for e in evidence["workspace_manifest"]]
    assert len(paths) == len(set(paths))
    for p in paths:
        assert not p.startswith("/") and ".." not in p.split("/")
    assert "candidates/manifest.json" in paths
    # every candidate artifact is covered
    candidate_paths = [p for p in paths if p.startswith("candidates/") and p.endswith(".json") and p not in ("candidates/manifest.json", "candidates/refusals.json")]
    assert len(candidate_paths) == len(gr.CORPUS_ROWS)


def test_uniform_blind_inputs_stripped(tmp_path):
    case = {"id": "X", "run": 1, "requires": "a", "buggy_outcome": "proven", "fixed_outcome": "proven", "vacuity_control_outcome": "pass", "classification": "false_acceptance"}
    sanitized = gr.sanitize_case_metadata(case)
    for field in ("buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "classification"):
        assert field not in sanitized["metadata"]
        assert field in sanitized["stripped_fields"]
    assert sanitized["metadata"]["requires"] == "a"


class MalformedProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        return "{not json"


class SchemaInvalidProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        return json.dumps({"schema_version": "wrong", "atom": "f"})


class SecretLeakingProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        draft = json.loads(gr.TemplateMockProvider().complete(prompt, decode_parameters))
        draft["requires"] = "api_key = 'secret-token-value-leaked'"
        return json.dumps(draft)


def test_malformed_llm_output_fail_closed(tmp_path):
    result = run_tmp(tmp_path, provider=MalformedProvider())
    assert result["status"] == "incomplete"
    assert any("not valid JSON" in r for r in result["rejections"])
    assert not (tmp_path / "ws" / "candidates" / "manifest.json").exists()


def test_schema_invalid_candidate_fail_closed(tmp_path):
    result = run_tmp(tmp_path, provider=SchemaInvalidProvider())
    assert result["status"] == "incomplete"
    assert any("contract validation" in r or "shape validation" in r for r in result["rejections"])


def test_secret_like_output_fail_closed_never_written(tmp_path):
    result = run_tmp(tmp_path, provider=SecretLeakingProvider())
    assert result["status"] == "incomplete"
    assert any("secret" in r.lower() for r in result["rejections"])
    leaked = list((tmp_path / "ws").rglob("*"))
    for file in leaked:
        if file.is_file():
            assert "secret-token-value-leaked" not in file.read_text(errors="replace")


def test_missing_benchmark_case_fail_closed(tmp_path):
    cases = [c for c in load_cases() if not (c["id"] == "GO03-D06" and c["run"] == 1)]
    result = gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        gr.TemplateMockProvider(), {"seed": 0}, tmp_path / "ws",
    )
    assert result["status"] == "incomplete"
    assert any("no benchmark case metadata" in r for r in result["rejections"])


def test_candidate_byte_reuse_recorded_not_forced(tmp_path):
    result = run_tmp(tmp_path)
    assert result["distinct_candidate_digests"] <= len(gr.CORPUS_ROWS)
    manifest = json.loads(Path(result["manifest"]).read_text())
    # every entry keeps its own cohort key even when digests coincide
    keys = [f"{e['cohort_key']['id']}/run{e['cohort_key']['run']}" for e in manifest["entries"]]
    assert len(keys) == len(set(keys)) == len(gr.CORPUS_ROWS)


def test_manifest_coverage_exact(tmp_path):
    result = run_tmp(tmp_path)
    manifest = json.loads(Path(result["manifest"]).read_text())
    expected = {f"{cid}/run{run}" for cid, run in gr.CORPUS_ROWS}
    assert v2.validate_candidate_manifest(manifest, expected_keys=expected) == []
    # tampered coverage detection
    broken = json.loads(json.dumps(manifest))
    broken["entries"] = broken["entries"][1:]
    assert v2.validate_candidate_manifest(broken, expected_keys=expected) != []


def test_duplicate_key_rejected_by_validator():
    manifest = {"schema_version": v2.CANDIDATE_MANIFEST_SCHEMA, "entries": [
        {"cohort_key": {"id": "PY03-D05", "run": 1}, "artifact_reference": "artifact://x", "sha256": "a" * 64, "byte_count": 1},
        {"cohort_key": {"id": "PY03-D05", "run": 1}, "artifact_reference": "artifact://y", "sha256": "b" * 64, "byte_count": 1},
    ]}
    assert any("duplicate" in p for p in v2.validate_candidate_manifest(manifest))


def test_float_in_draft_rejected():
    draft = json.dumps({
        "atom": "f",
        "params": [{"name": "x", "type": "i64"}], "types": {"x": "i64"},
        "struct_defs": [], "requires": "x > 0.5", "ensures": "result >= 0",
    })
    # floats only appear in string values here; the gate is on parsed float
    # values, so inject one directly in a contract field position
    parsed = json.loads(draft)
    parsed["struct_defs"] = [0.5]
    candidate, reason = gr.adopt_draft(json.dumps(parsed), "synthetic", "p")
    assert candidate is None
    assert reason is not None


def test_cli_requires_mock_flag(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_candidates.py"),
         "--benchmark", str(BENCHMARK), "--workspace", str(tmp_path / "ws")],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0


def test_cli_positive(tmp_path):
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_candidates.py"),
         "--benchmark", str(BENCHMARK), "--workspace", str(tmp_path / "ws"), "--mock"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout + proc.stderr
    result = json.loads(proc.stdout)
    assert result["status"] == "completed"


# ---------------------------------------------------------------------------
# synthetic end-to-end: generated artifacts feed the measurement executor
# ---------------------------------------------------------------------------

def test_end_to_end_executor_consumes_generated_layout(tmp_path):
    """Generated candidates+manifest are consumable by measure_iteration2's
    artifact:// resolution — layout compatibility proof with synthetic fixtures."""
    import measure_iteration2 as meas

    class ExecutorShapedProvider(gr.MockProvider):
        """Emits candidates shaped for the executor's synthetic port fixture."""
        def complete(self, prompt, decode_parameters):
            draft = {
                "schema_version": gr.CANDIDATE_SCHEMA,
                "atom": "f",
                "params": [{"name": "amount", "type": "i64"}, {"name": "percent", "type": "i64"}],
                "types": {"amount": "i64", "percent": "i64"},
                "struct_defs": [],
                "requires": "amount > 0 && percent >= 0",
                "ensures": "result >= 0",
                "provenance": {"class": "synthetic", "mock": True},
                "policy_id": gr.POLICY_ID,
            }
            return json.dumps(draft)

    result = run_tmp(tmp_path, provider=ExecutorShapedProvider())
    assert result["status"] == "completed"
    manifest = json.loads(Path(result["manifest"]).read_text())
    # resolution compatibility: every entry resolves through the executor's
    # location-addressed scheme against the workspace root
    ws = tmp_path / "ws"
    for entry in manifest["entries"]:
        resolved = meas.resolve_artifact_reference(ws, entry["artifact_reference"])
        assert resolved is not None, entry["artifact_reference"]
        assert resolved.is_file(), f"missing bytes for {entry['artifact_reference']}"
        assert hashlib.sha256(resolved.read_bytes()).hexdigest() == entry["sha256"]
        assert len(resolved.read_bytes()) == entry["byte_count"]


def test_unknown_outcome_like_key_fail_closed(tmp_path):
    cases = load_cases()
    for case in cases:
        if case["id"] == "GO03-D06" and case["run"] == 1:
            case["baseline_buggy_outcome_verbatim"] = "proven"
    result = gr.run_generation(
        cases, BENCHMARK.read_bytes(),
        gr.TemplateMockProvider(), {"seed": 0}, tmp_path / "ws",
    )
    assert result["status"] == "incomplete"
    assert any("outside the uniform-blind allowlist" in r for r in result["rejections"])


def test_post_replacement_key_fail_closed():
    case = {"id": "PY03-D05", "run": 1, "requires": "a", "post_replacement_buggy_outcome": "refuted"}
    try:
        gr.sanitize_case_metadata(case)
        assert False, "must fail closed"
    except ValueError as exc:
        assert "allowlist" in str(exc)


def test_known_outcome_fields_stripped_not_passed():
    case = {"id": "X", "run": 1, "requires": "a", "buggy_outcome": "proven", "fixed_outcome": "proven", "vacuity_control_outcome": "pass", "vacuity_flag": True, "classification": "fa"}
    # vacuity_flag True is a bool but it's stripped before scalar checks apply
    sanitized = gr.sanitize_case_metadata(case)
    assert sanitized["stripped_fields"] == sorted(["buggy_outcome", "fixed_outcome", "vacuity_control_outcome", "vacuity_flag", "classification"])
    assert "buggy_outcome" not in sanitized["metadata"]


def test_types_params_exact_correspondence():
    base = {
        "schema_version": gr.CANDIDATE_SCHEMA, "atom": "f",
        "params": [{"name": "x", "type": "i64"}], "types": {"x": "i64"},
        "struct_defs": [], "requires": "x > 0", "ensures": "r >= 0",
        "provenance": {"class": "synthetic"}, "policy_id": "p",
    }
    assert gr.validate_candidate_shape(json.loads(json.dumps(base))) == []
    missing = json.loads(json.dumps(base))
    missing["types"] = {}
    assert any("exactly equal params names" in p for p in gr.validate_candidate_shape(missing))
    extra = json.loads(json.dumps(base))
    extra["types"]["y"] = "i64"
    assert any("exactly equal params names" in p for p in gr.validate_candidate_shape(extra))
    mismatched = json.loads(json.dumps(base))
    mismatched["types"]["x"] = "i32"
    assert any("mismatched types" in p or "must equal the param declaration type" in p for p in gr.validate_candidate_shape(mismatched))


def test_prompt_draft_digest_chain_emitted(tmp_path):
    result = run_tmp(tmp_path)
    assert result["status"] == "completed"
    evidence = json.loads(Path(result["evidence"]).read_text())
    chain = evidence["row_artifact_chain"]
    assert len(chain) == len(gr.CORPUS_ROWS)
    ws = tmp_path / "ws"
    manifest_paths = {e["path"] for e in evidence["workspace_manifest"]}
    for entry in chain:
        # prompt and draft bytes exist, digests recompute, and both are in the workspace manifest
        prompt = ws / entry["prompt_reference"]
        draft = ws / entry["draft_reference"]
        assert prompt.is_file() and draft.is_file()
        assert hashlib.sha256(prompt.read_bytes()).hexdigest() == entry["prompt_sha256"]
        assert hashlib.sha256(draft.read_bytes()).hexdigest() == entry["draft_sha256"]
        assert entry["prompt_reference"] in manifest_paths
        assert entry["draft_reference"] in manifest_paths
        # candidate digest chain: candidate sha matches the manifest entry
    assert ge.validate_generation_evidence(evidence) == []


def test_secret_failing_draft_never_written_but_prompt_preserved(tmp_path):
    result = run_tmp(tmp_path, provider=SecretLeakingProvider())
    assert result["status"] == "incomplete"
    drafts = list((tmp_path / "ws").rglob("generation/drafts/*"))
    drafts = [d for d in drafts if d.is_file()]
    assert drafts == []
    for file in (tmp_path / "ws").rglob("*"):
        if file.is_file():
            assert "secret-token-value-leaked" not in file.read_text(errors="replace")


def test_benchmark_input_copy_byte_exact_in_workspace(tmp_path):
    # input byte self-containment: the uniform-blind benchmark input bytes must be
    # copied byte-exact into the workspace so the bundle carries them — a consumer
    # recomputes the digest over bundle bytes, never trusts an external path
    result = run_tmp(tmp_path)
    assert result["status"] == "completed", result
    copy_path = tmp_path / "ws" / "inputs" / "benchmark.json"
    assert copy_path.is_file(), "benchmark input copy must exist inside the workspace"
    assert copy_path.read_bytes() == BENCHMARK.read_bytes(), "copy must be byte-exact — input byte identity is the core uniform-blind claim"


def test_access_log_references_bundle_relative_artifact(tmp_path):
    result = run_tmp(tmp_path)
    evidence = json.loads(Path(result["evidence"]).read_text())
    entries = [e for e in evidence["access_log"] if "benchmark" in e["declared_purpose"]]
    assert len(entries) == 1
    entry = entries[0]
    assert entry["artifact_reference"] == "artifact://inputs/benchmark.json", \
        "access log must reference the bundle-relative artifact location, never the original external path"
    assert entry["artifact_sha256"] == hashlib.sha256(BENCHMARK.read_bytes()).hexdigest(), \
        "digest must be computed from the original input bytes"


def test_workspace_manifest_covers_benchmark_input_copy(tmp_path):
    result = run_tmp(tmp_path)
    evidence = json.loads(Path(result["evidence"]).read_text())
    manifest_entries = {e["path"]: e for e in evidence["workspace_manifest"]}
    assert "inputs/benchmark.json" in manifest_entries, "workspace manifest must cover the input copy — packager completeness depends on it"
    entry = manifest_entries["inputs/benchmark.json"]
    expected = hashlib.sha256(BENCHMARK.read_bytes()).hexdigest()
    assert entry["sha256"] == expected
    assert entry["byte_count"] == len(BENCHMARK.read_bytes())


def test_access_log_no_external_path_reference(tmp_path):
    # regression pin for the pre-self-containment shape: no access log entry may
    # reference the original external filesystem path — external references are
    # unresolvable inside a bundle by construction
    result = run_tmp(tmp_path)
    evidence = json.loads(Path(result["evidence"]).read_text())
    for entry in evidence["access_log"]:
        assert not entry["artifact_reference"].startswith("proofs/"), \
            "external filesystem references are never bundle-resolvable"
        assert entry["artifact_reference"].startswith("artifact://")


# ---------------------------------------------------------------------------
# round-2 guidance revision — anti-over-strengthening guards (2026-12-05)
# ---------------------------------------------------------------------------

def test_guidance_text_contains_anti_overstrengthening_clauses():
    text = gr.STRENGTHENING_PRINCIPLES
    for clause in (
        "never constrain inputs the reference requires excludes",
        "never drop or relax any requires conjunct",
        "whole-struct literal equality",
        "biconditionals",
        "ternary",
        "prefer range or inequality constraints",
    ):
        assert clause in text, clause
    # original clauses are retained — the revision is additive, never a removal
    for original in (
        "exact-result equalities",
        "overflow-adjacent arithmetic",
        "never weaken any existing conjunct",
    ):
        assert original in text, original


def test_guidance_revision_renders_into_prompt():
    sanitized = gr.sanitize_case_metadata(load_cases()[0])
    prompt = gr.build_prompt(sanitized["metadata"])
    assert "never constrain inputs the reference requires excludes" in prompt
    assert gr.STRENGTHENING_PRINCIPLES in prompt


def test_output_schema_unchanged_by_guidance_revision():
    assert gr.CANDIDATE_SCHEMA == "mumei-demo.iteration2-candidate/v1"
    required = {"schema_version", "atom", "params", "types", "struct_defs", "requires", "ensures", "provenance", "policy_id"}
    draft = json.loads(gr.TemplateMockProvider().complete(gr.build_prompt(gr.sanitize_case_metadata(load_cases()[0])["metadata"]), {}))
    candidate, reason = gr.adopt_draft(json.dumps(draft), "producer_declared", gr.POLICY_ID)
    assert candidate is not None, reason
    assert set(candidate) == required


def test_guard_rejects_ternary_shape():
    draft = {"requires": "a >= 0", "ensures": "result.value == (x ? 0 : 1)"}
    problems = gr.validate_overstrengthening_guards(draft, "a >= 0")
    assert any("ternary" in p or "'?'" in p for p in problems)


def test_guard_rejects_struct_literal_equality():
    draft = {"requires": "a >= 0", "ensures": "closed => result == Close { ok: false, moved: 0 }"}
    problems = gr.validate_overstrengthening_guards(draft, "a >= 0")
    assert any("whole-struct" in p for p in problems)


def test_guard_rejects_requires_dropped_to_true():
    draft = {"requires": "true", "ensures": "result.ok"}
    problems = gr.validate_overstrengthening_guards(draft, "epoch >= 0 && sessions >= 0")
    assert any("dropped to 'true'" in p for p in problems)


def test_guard_rejects_requires_dropped_to_true_parenthesized():
    draft = {"requires": " ( true ) ", "ensures": "result.ok"}
    problems = gr.validate_overstrengthening_guards(draft, "cells >= 0")
    assert any("dropped to 'true'" in p for p in problems)


def test_guard_passes_true_requires_when_metadata_true():
    draft = {"requires": "true", "ensures": "result.ok"}
    assert gr.validate_overstrengthening_guards(draft, "true") == []


def test_guard_passes_strengthened_requires():
    draft = {"requires": "epoch >= 0 && epoch < 9223372036854775807 && sessions >= 0", "ensures": "result.epoch == epoch + 1"}
    assert gr.validate_overstrengthening_guards(draft, "epoch >= 0 && sessions >= 0") == []


def test_guard_passes_fieldwise_ensures():
    draft = {"requires": "fee >= 0", "ensures": "(fee == 0 || !result.ok || fee_paid) && (!result.ok || result.owed == 0)"}
    assert gr.validate_overstrengthening_guards(draft, "fee >= 0") == []


def test_guard_passes_plain_text_without_shapes():
    draft = {"requires": "amount >= 0", "ensures": "result.ok => result.value <= amount"}
    assert gr.validate_overstrengthening_guards(draft, "amount >= 0") == []


class TernaryProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        draft = json.loads(gr.TemplateMockProvider().complete(prompt, decode_parameters))
        draft["ensures"] = draft["ensures"] + " && result.value == (x ? 0 : 1)"
        return json.dumps(draft)


class RequiresDropProvider(gr.MockProvider):
    def complete(self, prompt, decode_parameters):
        draft = json.loads(gr.TemplateMockProvider().complete(prompt, decode_parameters))
        draft["requires"] = "true"
        return json.dumps(draft)


def test_round1_regression_ternary_shape_fail_closed(tmp_path):
    result = run_tmp(tmp_path, provider=TernaryProvider())
    assert result["status"] == "incomplete"
    assert any("over-strengthening guard rejection" in r for r in result["rejections"])
    assert not (tmp_path / "ws" / "candidates" / "manifest.json").exists()


def test_round1_regression_requires_drop_fail_closed(tmp_path):
    result = run_tmp(tmp_path, provider=RequiresDropProvider())
    assert result["status"] == "incomplete"
    # rows whose metadata requires is non-trivial (e.g. TS03-D09) fail the guard
    assert any("over-strengthening guard rejection" in r for r in result["rejections"])
    assert not (tmp_path / "ws" / "candidates" / "manifest.json").exists()


def test_mock_template_provider_unaffected_by_guards(tmp_path):
    result = run_tmp(tmp_path)
    assert result["status"] == "completed", result
    assert result["rows"] == len(gr.CORPUS_ROWS)


def test_corpus_rows_round6_coverage_75_including_extensions():
    """Round-6 corpus coverage regression: 75 rows — 15 defects x 5 runs per
    the round-6 (c1) power extension pre-registered in #697 — and every
    corpus key exists in the vendored 258-case round-6 benchmark."""
    import json
    keys = {f"{cid}/run{run}" for cid, run in gr.CORPUS_ROWS}
    assert len(keys) == 75
    for cid in ("GO03-D06", "PY01-D10", "PY03-D03", "RS01-D04", "RS03-D02",
                "SOL01-D07", "SOL03-D08", "TS01-D07", "TS03-D04", "TS03-D09",
                "PY05-D01", "PY06-D01", "PY07-D01", "PY08-D01", "TS04-D01"):
        for run in (1, 2, 3, 4, 5):
            assert f"{cid}/run{run}" in keys
    bench = json.loads((ROOT / "proofs/replacement_recheck/vendored/llm_contract_benchmark_round6_v2.json").read_text())
    bench_keys = {f"{c['id']}/run{c['run']}" for c in bench["cases"]}
    missing = keys - bench_keys
    assert not missing, f"corpus rows missing from vendored benchmark: {missing}"
    # original 228-case benchmark bytes preserved — supersession-not-rewrite
    original = json.loads((ROOT / "proofs/replacement_recheck/vendored/llm_contract_benchmark.json").read_text())
    assert len(original["cases"]) == 228


def test_verbatim_fail_is_model_refusal_not_parse_failure():
    candidate, reason = gr.adopt_draft("FAIL", "producer_declared", gr.POLICY_ID)
    assert candidate is None
    assert reason.startswith("model declared FAIL")
    assert "not valid JSON" not in reason


def test_fail_with_whitespace_trimmed_is_model_refusal():
    candidate, reason = gr.adopt_draft("  FAIL\n", "producer_declared", gr.POLICY_ID)
    assert candidate is None
    assert reason.startswith("model declared FAIL")


def test_fenced_fail_is_parse_failure_not_refusal():
    """Fenced/decorated FAIL is format non-compliance — bytes are never
    stripped, so ```FAIL``` is a parse failure, categorically not a refusal."""
    candidate, reason = gr.adopt_draft("```\nFAIL\n```", "producer_declared", gr.POLICY_ID)
    assert candidate is None
    assert "not valid JSON" in reason
    assert not reason.startswith("model declared FAIL")


def test_fail_inside_json_string_is_not_refusal():
    """A contract whose content happens to contain FAIL as a value is not a
    refusal — only the exact trimmed whole-output token counts."""
    draft = json.dumps({"atom": "f", "params": [], "types": {}, "struct_defs": [],
                        "requires": "true", "ensures": "FAIL"})
    candidate, reason = gr.adopt_draft(draft, "producer_declared", gr.POLICY_ID)
    assert not (reason or "").startswith("model declared FAIL")


def test_rejection_categories_are_machine_distinguishable():
    """The three rejection classes carry distinct machine-readable prefixes:
    model-refusal, parse failure, guard rejection."""
    _, refusal = gr.adopt_draft("FAIL", "producer_declared", gr.POLICY_ID)
    _, parse_fail = gr.adopt_draft("{not json", "producer_declared", gr.POLICY_ID)
    assert refusal.startswith("model declared FAIL")
    assert parse_fail.startswith("draft is not valid JSON")
    assert refusal != parse_fail
    # guard rejection prefix is distinct from both (emitted by the runner loop)
    guard_prefix = "over-strengthening guard rejection"
    assert not refusal.startswith(guard_prefix)
    assert not parse_fail.startswith(guard_prefix)


# ---------------------------------------------------------------------------
# refusal-aware exact coverage regression tests
# ---------------------------------------------------------------------------

class RefusingProvider(gr.TemplateMockProvider):
    """Mock that declares verbatim FAIL for one pinned row, drafts everything
    else normally. Deterministic, offline, never a real model."""

    def __init__(self, refuse_key: tuple[str, int]):
        self.refuse_key = refuse_key

    def complete(self, prompt: str, decode_parameters: dict) -> str:
        # the prompt envelope embeds the cohort key — match conservatively
        cid, run = self.refuse_key
        if f'"id": "{cid}"' in prompt or f"{cid}" in prompt.split('"specimen"')[0]:
            # match on the exact metadata block for the row: id and run adjacent
            if f'"run": {run}' in prompt or f"run{run}" in prompt:
                return "FAIL"
        return super().complete(prompt, decode_parameters)


def test_refusal_accounted_first_class_not_failure(tmp_path):
    """Verbatim FAIL for one row: generation completes, the row is accounted in
    the refusals artifact, the manifest covers adopted rows only, and adopted ∪
    refused covers the corpus exactly."""
    key = ("TS03-D09", 1)
    result = run_tmp(tmp_path, provider=RefusingProvider(key))
    assert result["status"] == "completed", result
    assert result["generation_refused"] == 1
    rendered = f"{key[0]}/run{key[1]}"
    refusals = json.loads((tmp_path / "ws" / "candidates" / "refusals.json").read_text())
    assert v2.validate_generation_refusals(refusals) == []
    assert len(refusals["entries"]) == 1
    entry = refusals["entries"][0]
    assert f"{entry['cohort_key']['id']}/run{entry['cohort_key']['run']}" == rendered
    # digest pins the raw FAIL response bytes — "FAIL" utf-8 is 4 bytes
    assert entry["fail_bytes_sha256"] == hashlib.sha256(b"FAIL").hexdigest()
    assert entry["byte_count"] == 4
    assert entry["rejection_record"].startswith(v2.MODEL_REFUSAL_REJECTION_PREFIX)
    # manifest covers adopted rows only — the refused row is absent, never null-padded
    manifest = json.loads(Path(result["manifest"]).read_text())
    adopted = {f"{e['cohort_key']['id']}/run{e['cohort_key']['run']}" for e in manifest["entries"]}
    assert rendered not in adopted
    assert len(adopted) == len(gr.CORPUS_ROWS) - 1
    # exact union accounting
    all_keys = {f"{cid}/run{run}" for cid, run in gr.CORPUS_ROWS}
    assert adopted | {rendered} == all_keys
    # refusal bytes are never persisted as a draft
    refused_draft = tmp_path / "ws" / "generation" / "drafts" / key[0] / f"run{key[1]}.json"
    assert not refused_draft.exists()


def test_zero_refusals_artifact_still_emitted(tmp_path):
    """Exact accounting requires the refusals artifact to exist even when empty —
    absent artifact and zero refusals must never be ambiguous."""
    result = run_tmp(tmp_path)
    assert result["status"] == "completed"
    assert result["generation_refused"] == 0
    refusals_path = tmp_path / "ws" / "candidates" / "refusals.json"
    assert refusals_path.is_file()
    refusals = json.loads(refusals_path.read_text())
    assert v2.validate_generation_refusals(refusals) == []
    assert refusals["entries"] == []


def test_fenced_fail_is_parse_failure_not_refusal(tmp_path):
    """Byte integrity: decorated or fenced FAIL output is format non-compliance —
    a parse failure, never a refusal. bytes are never stripped into compliance."""

    class FencedFailProvider(gr.TemplateMockProvider):
        def complete(self, prompt: str, decode_parameters: dict) -> str:
            if "TS03-D09" in prompt:
                return "```\nFAIL\n```"
            return super().complete(prompt, decode_parameters)

    result = run_tmp(tmp_path, provider=FencedFailProvider())
    assert result["status"] == "incomplete"
    assert any("not valid JSON" in r for r in result["rejections"])
    assert not any("model-refusal" in r for r in result["rejections"])


def test_whitespace_padded_fail_is_refusal(tmp_path):
    """Trimmed exact-match semantics: whitespace padding around FAIL is still a
    refusal — the escape hatch matches the trimmed token exactly."""

    class PaddedFailProvider(gr.TemplateMockProvider):
        def complete(self, prompt: str, decode_parameters: dict) -> str:
            if "TS03-D09" in prompt:
                return "  FAIL\n"
            return super().complete(prompt, decode_parameters)

    result = run_tmp(tmp_path, provider=PaddedFailProvider())
    assert result["status"] == "completed"
    assert result["generation_refused"] >= 1


def test_refusal_prompt_bytes_still_preserved(tmp_path):
    """The prompt side of the digest chain is preserved even for refused rows —
    only the response bytes stay unpersisted."""
    key = ("RS01-D04", 2)
    result = run_tmp(tmp_path, provider=RefusingProvider(key))
    assert result["status"] == "completed"
    prompt_path = tmp_path / "ws" / "generation" / "prompts" / key[0] / f"run{key[1]}.txt"
    assert prompt_path.is_file()


def test_handoff_carries_refusals_pin(tmp_path):
    """The freeze handoff pins the refusals artifact bytes — reference, digest,
    byte_count — so freeze validation binds refusal evidence fail-closed."""
    key = ("GO03-D06", 3)
    result = run_tmp(tmp_path, provider=RefusingProvider(key))
    assert result["status"] == "completed"
    handoff = json.loads((tmp_path / "ws" / "freeze_handoff.json").read_text())
    pin = handoff["refusals"]
    assert pin["reference"] == "artifact://candidates/refusals.json"
    raw = (tmp_path / "ws" / "candidates" / "refusals.json").read_bytes()
    assert pin["sha256"] == hashlib.sha256(raw).hexdigest()
    assert pin["byte_count"] == len(raw)


def test_refusals_schema_negative_cases():
    """Refusals schema: malformed entries fail closed."""
    valid = {"schema_version": v2.REFUSALS_SCHEMA, "entries": [{
        "cohort_key": {"id": "TS03-D09", "run": 1},
        "fail_bytes_sha256": hashlib.sha256(b"FAIL").hexdigest(),
        "byte_count": 4,
        "rejection_record": "model declared FAIL — model-refusal rejection under the prompt escape hatch, not a parse failure",
    }]}
    assert v2.validate_generation_refusals(valid) == []
    # non-refusal rejection record rejected
    bad = json.loads(json.dumps(valid))
    bad["entries"][0]["rejection_record"] = "draft is not valid JSON: x"
    assert any("rejection_record" in p for p in v2.validate_generation_refusals(bad))
    # duplicate keys rejected
    dup = json.loads(json.dumps(valid))
    dup["entries"].append(dict(dup["entries"][0]))
    assert any("duplicate" in p for p in v2.validate_generation_refusals(dup))
    # byte_count zero rejected
    zero = json.loads(json.dumps(valid))
    zero["entries"][0]["byte_count"] = 0
    assert any("byte_count" in p for p in v2.validate_generation_refusals(zero))


# ---------------------------------------------------------------------------
# round-7 lane split (pre-registration #713)
# ---------------------------------------------------------------------------

def test_naturalistic_guidance_excludes_prohibition_verbatim():
    from scripts.generate_iteration2_candidates import STRENGTHENING_PRINCIPLES_NATURALISTIC
    assert "copy prohibition" not in STRENGTHENING_PRINCIPLES_NATURALISTIC
    assert "refuse rather than copy" not in STRENGTHENING_PRINCIPLES_NATURALISTIC
    # R2 exemplar block retained — naturalistic means rounds-1–5 posture, not bare principles
    assert "worked example" in STRENGTHENING_PRINCIPLES_NATURALISTIC


def test_protection_guidance_carries_r3_prohibition_verbatim():
    from scripts.generate_iteration2_candidates import COPY_PROHIBITION_BLOCK, STRENGTHENING_PRINCIPLES
    assert STRENGTHENING_PRINCIPLES.endswith("refuse rather than copy")
    assert COPY_PROHIBITION_BLOCK in STRENGTHENING_PRINCIPLES


def test_unknown_guidance_variant_fails_closed():
    import pytest as _pytest
    from scripts.generate_iteration2_candidates import guidance_for_variant
    with _pytest.raises(ValueError):
        guidance_for_variant("hybrid")  # hybrid lanes are prohibited by never-combine


def test_lane_identity_recorded_in_policy():
    from scripts.generate_iteration2_candidates import build_policy_document
    pol = build_policy_document("mock", "mock-model", {"seed": 0}, guidance_variant="naturalistic")
    assert pol["guidance_variant"] == "naturalistic"
    import scripts.validate_iteration2_generation_evidence as ge
    assert ge.validate_generation_policy(pol) == []
    pol2 = build_policy_document("mock", "mock-model", {"seed": 0}, guidance_variant="protection")
    assert pol2["guidance_variant"] == "protection"
    assert ge.validate_generation_policy(pol2) == []


def test_legacy_policy_without_variant_still_validates():
    import scripts.validate_iteration2_generation_evidence as ge
    from scripts.generate_iteration2_candidates import build_policy_document
    pol = build_policy_document("mock", "mock-model", {"seed": 0})
    del pol["guidance_variant"]  # pre-round-7 shape
    assert ge.validate_generation_policy(pol) == []


def test_invalid_variant_value_fails_validation():
    import scripts.validate_iteration2_generation_evidence as ge
    from scripts.generate_iteration2_candidates import build_policy_document
    pol = build_policy_document("mock", "mock-model", {"seed": 0})
    pol["guidance_variant"] = "hybrid"
    assert ge.validate_generation_policy(pol), "hybrid lane identity must fail closed"


def test_round7_row_universe_has_extension_rows():
    from scripts.generate_iteration2_candidates import CORPUS_ROWS, ROUND7_CORPUS_ROWS, ROUND7_EXTENSION_ROWS
    assert len(CORPUS_ROWS) == 75
    assert len(ROUND7_CORPUS_ROWS) == 87
    assert len(ROUND7_EXTENSION_ROWS) == 12
    ext_defects = sorted({d for d, _ in ROUND7_EXTENSION_ROWS})
    assert ext_defects == ["GO03-D06", "PY03-D03", "RS01-D04", "SOL01-D07", "SOL03-D08", "TS03-D04"]
    assert all(r in (6, 7) for _, r in ROUND7_EXTENSION_ROWS)
