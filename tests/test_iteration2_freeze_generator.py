"""Negative-heavy tests for the iteration-2 freeze plan generator machinery.

Uses the real iteration-1 report READ-ONLY as validation input, plus synthetic
mutated copies. No real iteration-2 outcomes are generated or observed; running
the generator is never a freeze execution.
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import generate_iteration2_freeze_plan as gen  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402

ROOT = Path(__file__).parent.parent
REAL_REPORT = ROOT / "proofs" / "replacement_recheck" / "measurement_report.json"
REF = "proofs/replacement_recheck/measurement_report.json"


def load_real():
    report, data, problems = gen.load_iteration1_report(REAL_REPORT)
    assert problems == []
    return report, data


def build(report=None, data=None):
    if report is None:
        report, data = load_real()
    return gen.build_plan(report, data, REF, None)


# ---------------------------------------------------------------------------
# positive: real artifact read-only input produces a schema-valid plan
# ---------------------------------------------------------------------------

def test_real_input_produces_valid_plan():
    plan, problems = build()
    assert problems == []
    assert plan is not None
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []


def test_visible_rows_are_fa_conservative_superset():
    plan, _ = build()
    visible = {f"{r['id']}/run{r['run']}" for r in plan["declared_iteration1_visible_rows"]["rows"]}
    report, _ = load_real()
    fa_rows = {f"{r['id']}/run{r['run']}" for r in report["rows"] if r["baseline_is_false_acceptance"]}
    assert fa_rows <= visible
    assert visible  # non-empty — real corpus has FA rows


def test_visible_subset_training_and_held_out_disjoint():
    plan, _ = build()
    visible = {f"{r['id']}/run{r['run']}" for r in plan["declared_iteration1_visible_rows"]["rows"]}
    training = {f"{k['id']}/run{k['run']}" for k in plan["cohorts"]["training"]["keys"]}
    held_out = {f"{k['id']}/run{k['run']}" for k in plan["cohorts"]["held_out"]["keys"]}
    assert visible <= training
    assert not (visible & held_out)


def test_all_cohorts_non_empty_and_no_defect_leak():
    plan, _ = build()
    defect_to_cohort = {}
    for name in v2.COHORT_NAMES:
        keys = plan["cohorts"][name]["keys"]
        assert keys, f"cohort {name} empty"
        for key in keys:
            defect = key["id"]
            # multiple runs of the same defect in one cohort are fine; splitting
            # one defect across DIFFERENT cohorts is a leak
            if defect in defect_to_cohort:
                assert defect_to_cohort[defect] == name, f"defect {defect} leaks across cohorts"
            defect_to_cohort[defect] = name


def test_labels_verbatim_not_rederived():
    plan, _ = build()
    report, _ = load_real()
    for name in v2.COHORT_NAMES:
        for key, label in plan["cohorts"][name]["baseline_labels"].items():
            row = next(r for r in report["rows"] if f"{r['id']}/run{r['run']}" == key)
            assert label["buggy_outcome"] == row["baseline_buggy_outcome_verbatim"]
            assert label["fixed_outcome"] == row["baseline_fixed_outcome_verbatim"]
            assert label["is_false_acceptance"] == row["baseline_is_false_acceptance"]
            assert label["is_correct_behavior"] == row["baseline_is_correct_behavior"]


def test_row_mapping_mechanical_unique():
    plan, _ = build()
    for name in v2.COHORT_NAMES:
        mapping = plan["cohorts"][name]["baseline_labels_binding"]["row_mapping"]
        assert len(set(mapping.values())) == len(mapping)
        assert all(v.startswith("rows[id=") for v in mapping.values())


def test_artifact_sha256_binding():
    plan, _ = build()
    report, data = load_real()
    import hashlib
    for name in v2.COHORT_NAMES:
        binding = plan["cohorts"][name]["baseline_labels_binding"]
        assert binding["sha256"] == hashlib.sha256(data).hexdigest()
        assert binding["artifact_schema"] == gen.INPUT_SCHEMA


def test_cli_end_to_end(tmp_path):
    import subprocess
    out = tmp_path / "plan.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_freeze_plan.py"),
         "--iteration1-report", str(REAL_REPORT), "--artifact-reference", REF, "--output", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, proc.stdout
    plan = json.loads(out.read_text())
    assert v2.validate_plan_v2(plan) == []
    # and the v2 validator CLI accepts it
    proc2 = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "validate_iteration2_v2_schemas.py"), "--plan", str(out)],
        capture_output=True, text=True,
    )
    assert proc2.returncode == 0


def test_candidate_manifest_pinning_without_document_negative():
    report, data = load_real()
    manifest = {"manifest_digest": "b" * 64, "manifest_reference": "synthetic://test-candidates", "byte_count": 42, "policy_document": {"reference": "synthetic://policy", "sha256": "a" * 64}}
    plan, problems = gen.build_plan(report, data, REF, manifest, executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("document is prohibited" in p for p in problems)


def test_candidate_manifest_pinning_positive():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=_raw(doc))
    assert problems == []
    assert plan["candidate_generation"]["candidate_bytes"]["manifest_digest"] == pin["manifest_digest"]
    assert plan["candidate_generation"]["provenance"]["class"] == "producer_declared"


def test_default_candidate_bytes_are_synthetic():
    plan, _ = build()
    assert plan["candidate_generation"]["provenance"]["class"] == "synthetic"
    assert "never a real freeze" in plan["candidate_generation"]["provenance"]["note"]


# ---------------------------------------------------------------------------
# negatives
# ---------------------------------------------------------------------------

def mutated_input(tmp_path, mutate):
    report, data = load_real()
    doc = copy.deepcopy(report)
    mutate(doc)
    path = tmp_path / "mutated.json"
    path.write_text(json.dumps(doc))
    return gen.load_iteration1_report(path)


def test_input_schema_mismatch_rejected(tmp_path):
    def m(doc):
        doc["schema"] = "wrong-schema"
    _, _, problems = mutated_input(tmp_path, m)
    assert any("exactly" in p for p in problems)


def test_duplicate_row_rejected(tmp_path):
    def m(doc):
        doc["rows"].append(dict(doc["rows"][0]))
    _, _, problems = mutated_input(tmp_path, m)
    assert any("duplicate row" in p for p in problems)


def test_missing_booleans_rejected(tmp_path):
    def m(doc):
        del doc["rows"][0]["baseline_is_false_acceptance"]
    _, _, problems = mutated_input(tmp_path, m)
    assert any("never re-derive" in p for p in problems)


def test_malformed_json_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text("{not json")
    _, _, problems = gen.load_iteration1_report(path)
    assert any("malformed JSON" in p for p in problems)


def test_empty_cohort_fails_closed():
    # craft rows where everything is visible -> non-training cohorts empty
    report, data = load_real()
    tiny = {"schema": gen.INPUT_SCHEMA, "rows": [dict(r) for r in report["rows"] if r["id"] == report["rows"][0]["id"]]}
    for row in tiny["rows"]:
        row["baseline_is_false_acceptance"] = True
    plan, problems = gen.build_plan(tiny, data, REF, None)
    assert plan is None
    assert any("empty" in p for p in problems)


def test_digest_mutation_invalidates_plan():
    plan, _ = build()
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    plan["classification"]["not_established_rules"].append("mutated after freeze")
    assert any("digest mismatch" in p for p in v2.validate_plan_v2(plan))


def test_selection_rule_is_fixed_verbatim():
    plan, _ = build()
    for name in v2.COHORT_NAMES:
        rule = plan["cohorts"][name]["selection_rule"]
        assert rule["rule_text"] == gen.SELECTION_RULE_TEXT
        assert rule["outcome_blind"] is True
    # the rule text never references outcome labels as selection inputs
    assert "outcome-dependent" in gen.SELECTION_RULE_TEXT  # only in the negation clause


def test_canonical_constants_shared_with_validator():
    plan, _ = build()
    assert plan["digest_manifest"]["canonicalization_spec"] == v2.CANONICALIZATION_SPEC
    assert plan["declared_iteration1_visible_rows"]["boundary"] == v2.VISIBLE_ROWS_BOUNDARY
    assert set(plan["admission_vocabulary_boundary"]["retention_vocabulary"]) == v2.RETENTION_VOCABULARY
    assert "unpinned" in plan["arithmetic_semantics_assumption"]


def test_resolution_unmeasurable_outside_training_is_structural():
    # corpus reality: only TS03-D09 is FA; confirmatory/held_out carry correct
    # baselines only, so false_acceptance_resolution is structurally
    # unmeasurable there — the machinery must not hide this distribution
    plan, _ = build()
    for name in ("confirmatory", "held_out"):
        labels = plan["cohorts"][name]["baseline_labels"]
        assert not any(l["is_false_acceptance"] for l in labels.values()), f"{name} unexpectedly carries FA rows"
    training_labels = plan["cohorts"]["training"]["baseline_labels"]
    assert any(l["is_false_acceptance"] for l in training_labels.values())


def test_selection_rule_never_references_outcome_labels():
    rule = gen.SELECTION_RULE_TEXT.lower()
    for banned in ("false acceptance", "false_acceptance", "correct behavior", "correct_behavior", "outcome label"):
        assert banned not in rule


def test_producer_declared_trust_basis_positive_validates():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=_raw(doc))
    assert problems == []
    prov = plan["candidate_generation"]["provenance"]
    assert prov["class"] == "producer_declared"
    assert prov["trust_basis"] == v2.PRODUCER_DECLARED_TRUST_BASIS
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []


def test_trust_basis_missing_or_invalid_negative():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=_raw(doc))
    assert problems == []
    tampered = json.loads(json.dumps(plan))
    del tampered["candidate_generation"]["provenance"]["trust_basis"]
    assert any("trust_basis" in p for p in v2.validate_plan_v2(tampered))
    tampered2 = json.loads(json.dumps(plan))
    tampered2["candidate_generation"]["provenance"]["trust_basis"] = "verified"
    assert any("trust_basis" in p for p in v2.validate_plan_v2(tampered2))


def test_composition_reflects_real_corpus():
    plan, _ = build()
    training = plan["cohorts"]["training"]["baseline_composition"]
    assert training["false_acceptance_rows"] == 3
    assert training["false_acceptance_distinct_defects"] == 1
    for name in ("confirmatory", "held_out", "auxiliary"):
        comp = plan["cohorts"][name]["baseline_composition"]
        assert comp["false_acceptance_rows"] == 0
        assert comp["false_acceptance_distinct_defects"] == 0
        assert comp["correct_behavior_rows"] > 0


def test_composition_tamper_detected():
    plan, _ = build()
    tampered = json.loads(json.dumps(plan))
    tampered["cohorts"]["training"]["baseline_composition"]["false_acceptance_rows"] = 0
    assert any("baseline_composition" in p for p in v2.validate_plan_v2(tampered))


def test_cli_malformed_candidate_manifest_fail_closed(tmp_path):
    import subprocess
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    out = tmp_path / "plan.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_freeze_plan.py"),
         "--iteration1-report", str(REAL_REPORT), "--artifact-reference", REF,
         "--candidate-manifest", str(bad), "--output", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "malformed" in proc.stdout
    assert not out.exists()


# ---------------------------------------------------------------------------
# task 44: manifest document validation + executor identity
# ---------------------------------------------------------------------------

PINNED_EXECUTOR = {"mode": "pinned_binary", "source_commit": "a" * 40, "binary_sha256": "a" * 64, "version": "mumei-v0"}


def _raw(doc):
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def _manifest_doc_for_plan(plan):
    entries = []
    for name in v2.COHORT_NAMES:
        for key in plan["cohorts"][name]["keys"]:
            entries.append({
                "cohort_key": key,
                "artifact_reference": f"synthetic://candidate/{key['id']}/run{key['run']}",
                "sha256": "b" * 64,
                "byte_count": 10,
            })
    return {"schema_version": v2.CANDIDATE_MANIFEST_SCHEMA, "entries": entries}


def _pin_for_doc(doc):
    import hashlib
    raw = _raw(doc)
    return {
        "manifest_digest": hashlib.sha256(raw).hexdigest(),
        "manifest_reference": "synthetic://candidates",
        "byte_count": len(raw),
        "policy_document": {"reference": "synthetic://policy", "sha256": "a" * 64},
        "refusals": {"reference": "synthetic://refusals", "sha256": "c" * 64, "byte_count": 2},
    }


def test_manifest_document_positive_roundtrip():
    # two-pass: build once to learn cohort keys, then validate the manifest doc
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert problems == []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []


def test_manifest_document_schema_mismatch():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    doc["schema_version"] = "wrong"
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("schema" in p for p in problems)


def test_manifest_document_duplicate_key():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    doc["entries"].append(dict(doc["entries"][0]))
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("duplicate" in p for p in problems)


def test_manifest_document_coverage_missing_key():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    doc["entries"] = doc["entries"][1:]
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("missing" in p for p in problems)


def test_manifest_document_wrong_digest():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    pin["manifest_digest"] = "0" * 64
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("digest" in p for p in problems)


def test_manifest_document_wrong_byte_count():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    pin["byte_count"] = pin["byte_count"] + 1
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc), executor_identity=dict(PINNED_EXECUTOR))
    assert plan is None
    assert any("byte_count" in p for p in problems)


def test_default_executor_is_synthetic_no_measurement():
    plan, _ = build()
    assert plan["measurement_executor"] == {"mode": "synthetic_no_measurement"}


def test_pinned_binary_executor_identity_positive():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=_raw(doc))
    assert problems == []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert v2.validate_plan_v2(plan) == []
    assert plan["measurement_executor"]["mode"] == "pinned_binary"


def test_pinned_executor_with_synthetic_candidates_coherence_negative():
    report, data = load_real()
    plan, problems = gen.build_plan(report, data, REF, None, executor_identity=dict(PINNED_EXECUTOR))
    assert problems == []
    plan["plan_digest"] = v2.plan_digest(plan)
    assert any("coherence" in p for p in v2.validate_plan_v2(plan))


def test_real_pin_with_synthetic_executor_rejected_by_generator():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    plan, problems = gen.build_plan(report, data, REF, pin, candidate_manifest_bytes=_raw(doc))
    assert plan is None
    assert any("pinned_binary" in p for p in problems)


def test_raw_bytes_digest_and_byte_count_semantics():
    report, data = load_real()
    plan0, _ = gen.build_plan(report, data, REF, None)
    doc = _manifest_doc_for_plan(plan0)
    pin = _pin_for_doc(doc)
    # whitespace-only difference in raw bytes must change the digest binding
    raw = _raw(doc)
    padded = raw + b"\n"
    plan, problems = gen.build_plan(report, data, REF, pin, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=padded)
    assert plan is None
    assert any("raw manifest artifact" in p for p in problems)
    # byte_count as candidate-content sum (not raw file length) is rejected
    pin2 = dict(pin)
    pin2["byte_count"] = sum(e["byte_count"] for e in doc["entries"])
    plan, problems = gen.build_plan(report, data, REF, pin2, executor_identity=dict(PINNED_EXECUTOR), candidate_manifest_bytes=raw)
    assert plan is None
    assert any("byte_count" in p for p in problems)


def test_invalidation_rules_verbatim_present():
    plan, _ = build()
    rules = plan["post_outcome_invalidation"]["rules"]
    assert rules == list(v2.REQUIRED_INVALIDATION_RULES)
    assert len(rules) == len(set(rules))


def test_cli_malformed_executor_identity_fail_closed(tmp_path):
    import subprocess
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    out = tmp_path / "plan.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_freeze_plan.py"),
         "--iteration1-report", str(REAL_REPORT), "--artifact-reference", REF,
         "--executor-identity", str(bad), "--output", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "malformed" in proc.stdout
    assert not out.exists()


def test_cli_pin_without_document_fail_closed(tmp_path):
    import subprocess
    pin = tmp_path / "pin.json"
    pin.write_text(json.dumps({"manifest_digest": "b" * 64, "manifest_reference": "x", "byte_count": 1}))
    out = tmp_path / "plan.json"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_iteration2_freeze_plan.py"),
         "--iteration1-report", str(REAL_REPORT), "--artifact-reference", REF,
         "--candidate-manifest", str(pin), "--output", str(out)],
        capture_output=True, text=True,
    )
    assert proc.returncode != 0
    assert "requires --candidate-manifest-document" in proc.stdout
    assert not out.exists()


def test_py05d01_fa_rows_land_in_training_like_ts03d09():
    """Round-2 cohort placement regression: PY05-D01 rows carrying
    baseline_is_false_acceptance=true (their production-derived labels are
    proven/proven — the FA shape) must land in training under the visible-rows
    rule, exactly like TS03-D09 — no special-casing."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "TS03-D09"][0])
    for run in (1, 2, 3):
        row = copy.deepcopy(template)
        row["id"] = "PY05-D01"
        row["run"] = run
        row["baseline_is_false_acceptance"] = True
        row["baseline_is_correct_behavior"] = False
        report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training_ids = {k["id"] for k in plan["cohorts"]["training"]["keys"]}
    assert "PY05-D01" in training_ids
    assert "TS03-D09" in training_ids
    # defect runs never split: all three PY05-D01 runs in training together
    py05_runs = sorted(k["run"] for k in plan["cohorts"]["training"]["keys"] if k["id"] == "PY05-D01")
    assert py05_runs == [1, 2, 3]
    for name in ("confirmatory", "held_out", "auxiliary"):
        assert "PY05-D01" not in {k["id"] for k in plan["cohorts"][name]["keys"]}
        assert plan["cohorts"][name]["keys"], f"cohort {name} must stay non-empty"


def test_py05d01_correct_behavior_rows_would_not_be_visible():
    """Negative control: if PY05-D01 rows were NOT false-acceptance shaped,
    they fall out of the visible set and rotate into non-training cohorts —
    the training placement is evidence-driven, not hardcoded."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "GO03-D06"][0])
    for run in (1, 2, 3):
        row = copy.deepcopy(template)
        row["id"] = "PY05-D01"
        row["run"] = run
        row["baseline_is_false_acceptance"] = False
        report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training_ids = {k["id"] for k in plan["cohorts"]["training"]["keys"]}
    assert "PY05-D01" not in training_ids


def test_py06d01_fa_rows_land_in_training_like_py05d01():
    """Round-3 cohort placement regression: PY06-D01 rows carrying
    baseline_is_false_acceptance=true (their production-derived labels are
    proven/proven — the FA shape, conservation clause omitted from baseline)
    must land in training under the visible-rows rule, exactly like PY05-D01
    and TS03-D09 — no special-casing."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "TS03-D09"][0])
    for run in (1, 2, 3):
        row = copy.deepcopy(template)
        row["id"] = "PY06-D01"
        row["run"] = run
        row["baseline_is_false_acceptance"] = True
        row["baseline_is_correct_behavior"] = False
        report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training_ids = {k["id"] for k in plan["cohorts"]["training"]["keys"]}
    assert "PY06-D01" in training_ids
    # defect runs never split: all three PY06-D01 runs in training together
    py06_runs = sorted(k["run"] for k in plan["cohorts"]["training"]["keys"] if k["id"] == "PY06-D01")
    assert py06_runs == [1, 2, 3]
    for name in ("confirmatory", "held_out", "auxiliary"):
        assert "PY06-D01" not in {k["id"] for k in plan["cohorts"][name]["keys"]}
        assert plan["cohorts"][name]["keys"], f"cohort {name} must stay non-empty"


def test_py06d01_correct_behavior_rows_would_not_be_visible():
    """Negative control: if PY06-D01 rows were NOT false-acceptance shaped,
    they fall out of the visible set and rotate into non-training cohorts —
    the training placement is evidence-driven, not hardcoded."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "GO03-D06"][0])
    for run in (1, 2, 3):
        row = copy.deepcopy(template)
        row["id"] = "PY06-D01"
        row["run"] = run
        row["baseline_is_false_acceptance"] = False
        report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training_ids = {k["id"] for k in plan["cohorts"]["training"]["keys"]}
    assert "PY06-D01" not in training_ids
def test_round4_extension_fa_rows_land_in_training_like_py05d01():
    """Round-4 cohort placement regression: PY07-D01/PY08-D01/TS04-D01 rows
    carrying baseline_is_false_acceptance=true (their production-derived labels
    are proven/proven — the FA shape) must land in training under the
    visible-rows rule, exactly like PY05-D01/PY06-D01 and TS03-D09 — no
    special-casing. Defect runs never split: all three runs per defect id
    in training together."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "TS03-D09"][0])
    for cid in ("PY07-D01", "PY08-D01", "TS04-D01"):
        for run in (1, 2, 3):
            row = copy.deepcopy(template)
            row["id"] = cid
            row["run"] = run
            row["baseline_is_false_acceptance"] = True
            row["baseline_is_correct_behavior"] = False
            report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training = plan["cohorts"]["training"]["keys"]
    training_ids = {k["id"] for k in training}
    for cid in ("PY07-D01", "PY08-D01", "TS04-D01"):
        assert cid in training_ids
        assert sorted(k["run"] for k in training if k["id"] == cid) == [1, 2, 3]
        for name in ("confirmatory", "held_out", "auxiliary"):
            assert cid not in {k["id"] for k in plan["cohorts"][name]["keys"]}
            assert plan["cohorts"][name]["keys"], f"cohort {name} must stay non-empty"


def test_round4_extension_correct_behavior_rows_would_not_be_visible():
    """Negative control: if round-4 extension rows were NOT false-acceptance
    shaped, they fall out of the visible set and rotate into non-training
    cohorts — the training placement is evidence-driven, not hardcoded."""
    import copy
    report, data = load_real()
    report = copy.deepcopy(report)
    template = copy.deepcopy([r for r in report["rows"] if r["id"] == "GO03-D06"][0])
    for cid in ("PY07-D01", "PY08-D01", "TS04-D01"):
        for run in (1, 2, 3):
            row = copy.deepcopy(template)
            row["id"] = cid
            row["run"] = run
            row["baseline_is_false_acceptance"] = False
            report["rows"].append(row)
    plan, problems = gen.build_plan(report, data, REF, None)
    assert not problems, problems
    training_ids = {k["id"] for k in plan["cohorts"]["training"]["keys"]}
    for cid in ("PY07-D01", "PY08-D01", "TS04-D01"):
        assert cid not in training_ids
