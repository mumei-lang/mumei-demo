"""Tests for contract-benchmark pre-registration machinery.

Machinery-only coverage: no measurement execution, no LLM calls, no
positive-control target selection anywhere in this file.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import contract_bench_preregistration as cb  # noqa: E402

CORPUS = ROOT / "tests/fixtures/contract-bench-prereg-corpus"
SCRIPT = ROOT / "scripts/contract_bench_preregistration.py"


def make_template(**overrides):
    doc = cb.build_template("test-measurement-1", CORPUS, 10, ["baseline", "treatment"])
    for key, value in overrides.items():
        doc[key] = value
    return doc


def freeze_template(doc=None):
    doc = doc or make_template()
    doc["state"] = "frozen"
    doc["created_at_utc"] = "2026-12-12T00:00:00Z"
    doc["hypothesis"]["statement"] = "treatment reduces malformed output rate"
    doc["hypothesis"]["primary_endpoint"] = "malformed_output rate difference"
    diff = ROOT / "tests/fixtures/contract-bench-prereg-corpus-intervention.diff"
    import hashlib

    doc["arms"][1]["intervention"] = {
        "description": "pinned prompt diff",
        "artifact_relpath": "tests/fixtures/contract-bench-prereg-corpus-intervention.diff",
        "artifact_sha256": hashlib.sha256(diff.read_bytes()).hexdigest(),
    }
    doc["arms"][0]["intervention"]["description"] = "unmodified baseline prompts"
    doc["harness_pins"].update({
        "mumei_demo_commit": "a" * 40,
        "mumei_version": "0.1.0",
        "verifier_binary_sha256": "b" * 64,
        "z3_version": "4.12.4",
        "model": "test-model",
        "endpoint": "https://example.invalid/v1",
        "temperature": 0.0,
    })
    doc["execution_rules"]["false_acceptance_definition"] = "buggy.outcome == 'proven'"
    return doc


def validate(doc, corpus=CORPUS):
    return cb.validate_preregistration(doc, ROOT, corpus)


def write_json(path: Path, obj) -> Path:
    path.write_bytes(cb.canonical_json(obj))
    return path


# ---------- cohort pinning ----------


def test_template_valid_against_live_corpus():
    assert validate(make_template()) == []


def test_cohort_entries_sorted_unique():
    entries = cb.build_cohort(CORPUS)["corpus_entries"]
    paths = [entry["path"] for entry in entries]
    assert paths == sorted(paths) == sorted(set(paths))
    assert "nested/case-three.mm" in paths


def test_corpus_digest_deterministic():
    assert cb.build_cohort(CORPUS)["corpus_digest"] == cb.build_cohort(CORPUS)["corpus_digest"]


def test_corpus_digest_is_content_hash():
    entries = cb.scan_corpus(CORPUS)
    digest = cb.corpus_digest(entries)
    mutated = [dict(entry) for entry in entries]
    mutated[0]["sha256"] = "0" * 64
    assert cb.corpus_digest(mutated) != digest


@pytest.mark.parametrize(
    "mutate",
    [
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"][0].update(sha256="0" * 64), id="entry-digest"),
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"][0].update(bytes=0), id="entry-bytes"),
        pytest.param(lambda doc: doc["cohort"].update(corpus_digest="0" * 64), id="corpus-digest"),
        pytest.param(lambda doc: doc["cohort"]["corpus_entries"].pop(0), id="entry-removal"),
        pytest.param(lambda doc: doc["cohort"].update(population_rule="pick later"), id="population-rule"),
    ],
)
def test_cohort_mutation_detected(mutate):
    doc = make_template()
    mutate(doc)
    assert validate(doc) != []


def test_unsorted_entries_rejected():
    doc = make_template()
    entries = doc["cohort"]["corpus_entries"]
    entries.reverse()
    doc["cohort"]["corpus_digest"] = cb.corpus_digest(entries)
    problems = validate(doc)
    assert any("sorted" in p for p in problems)


def test_live_corpus_drift_detected(tmp_path):
    drift = tmp_path / "corpus"
    import shutil

    shutil.copytree(CORPUS, drift)
    doc = cb.build_template("test-measurement-1", drift, 10, ["baseline", "treatment"])
    assert cb.validate_preregistration(doc, ROOT, drift) == []
    (drift / "case-one.mm").write_text("mutated content\n")
    problems = cb.validate_preregistration(doc, ROOT, drift)
    assert any("live corpus" in p for p in problems)


def test_live_corpus_new_file_detected(tmp_path):
    import shutil

    drift = tmp_path / "corpus"
    shutil.copytree(CORPUS, drift)
    doc = cb.build_template("test-measurement-1", drift, 10, ["baseline", "treatment"])
    (drift / "extra.mm").write_text("added after pinning\n")
    assert cb.validate_preregistration(doc, ROOT, drift) != []


@pytest.mark.parametrize("bad_path", ["/abs/x.mm", "../up.mm", "a//b.mm", "a/./b.mm", "a\\b.mm", ""])
def test_unsafe_corpus_relpath_rejected(bad_path):
    doc = make_template()
    doc["cohort"]["corpus_entries"][0]["path"] = bad_path or "x"
    if not bad_path:
        doc["cohort"]["corpus_entries"][0]["path"] = ""
    doc["cohort"]["corpus_digest"] = cb.corpus_digest(doc["cohort"]["corpus_entries"])
    problems = validate(doc)
    assert any("unsafe relpath" in p or "sorted" in p for p in problems)


def test_symlink_in_corpus_rejected(tmp_path):
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "real.mm").write_text("real\n")
    (corpus / "link.mm").symlink_to(corpus / "real.mm")
    with pytest.raises(ValueError, match="symlink"):
        cb.scan_corpus(corpus)


def test_empty_corpus_rejected(tmp_path):
    (tmp_path / "empty").mkdir()
    with pytest.raises(ValueError, match="empty"):
        cb.scan_corpus(tmp_path / "empty")


# ---------- strict json ----------


def test_strict_loads_rejects_duplicate_keys():
    with pytest.raises(ValueError, match="duplicate"):
        cb.strict_loads(b'{"a": 1, "a": 2}')


def test_strict_loads_rejects_non_finite():
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": NaN}')
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": Infinity}')


def test_strict_loads_rejects_negative_infinity_and_big_float():
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": -Infinity}')
    with pytest.raises(ValueError, match="non-finite"):
        cb.strict_loads(b'{"a": 1e999}')


def test_strict_loads_accepts_tokens_inside_strings():
    """Non-vacuity: 'Infinity'/'NaN' inside string values are not constants."""
    doc = cb.strict_loads(b'{"note": "foo Infinity bar", "x": ["NaN"], "y": 1.5}')
    assert doc["note"] == "foo Infinity bar"
    assert doc["x"] == ["NaN"]
    assert doc["y"] == 1.5


# ---------- state machine ----------


def test_template_with_timestamp_rejected():
    doc = make_template(created_at_utc="2026-12-12T00:00:00Z")
    assert validate(doc) != []


def test_frozen_template_valid():
    assert validate(freeze_template()) == []


@pytest.mark.parametrize(
    "bad_ts",
    ["2026-99-99T99:99:99Z", "2026-02-30T00:00:00Z", "2026-12-12T24:00:00Z", "not-a-date", "2026-12-12 00:00:00"],
)
def test_frozen_impossible_timestamp_rejected(bad_ts):
    doc = freeze_template()
    doc["created_at_utc"] = bad_ts
    assert validate(doc) != []


@pytest.mark.parametrize(
    "field,value",
    [
        ("statement", ""),
        ("statement", "   "),
        ("primary_endpoint", ""),
    ],
)
def test_frozen_hypothesis_required(field, value):
    doc = freeze_template()
    doc["hypothesis"][field] = value
    assert validate(doc) != []


def test_template_state_allows_empty_hypothesis():
    assert validate(make_template()) == []


# ---------- arms ----------


def test_single_arm_rejected():
    doc = cb.build_template("test-measurement-1", CORPUS, 10, ["baseline"])
    assert validate(doc) != []


def test_duplicate_arm_ids_rejected():
    doc = cb.build_template("test-measurement-1", CORPUS, 10, ["a", "a"])
    assert validate(doc) != []


def test_non_string_arm_id_rejected_without_crash():
    """Unhashable/non-string arm ids must produce problems, not exceptions."""
    doc = make_template()
    doc["arms"][0]["arm_id"] = ["unhashable"]
    problems = validate(doc)
    assert any("arm_id" in p for p in problems)
    doc = make_template()
    doc["arms"][0]["arm_id"] = 7
    assert validate(doc) != []


def test_empty_arm_id_rejected():
    doc = cb.build_template("test-measurement-1", CORPUS, 10, ["", "treatment"])
    assert validate(doc) != []


@pytest.mark.parametrize("bad_id", ["X", "has space", "a/b", "", "x"])
def test_measurement_id_format(bad_id):
    doc = make_template(measurement_id=bad_id)
    assert validate(doc) != []


@pytest.mark.parametrize("ok_id", ["round4-intervention-a", "cohort.measurement.v2", "abc"])
def test_measurement_id_format_valid(ok_id):
    doc = make_template(measurement_id=ok_id)
    assert validate(doc) == []


def test_two_control_arms_rejected():
    doc = make_template()
    doc["arms"][1]["role"] = "control"
    assert validate(doc) != []


def test_no_control_arm_rejected():
    doc = make_template()
    doc["arms"][0]["role"] = "treatment"
    assert validate(doc) != []


def test_relpath_without_digest_rejected():
    doc = make_template()
    doc["arms"][1]["intervention"]["artifact_relpath"] = "x.diff"
    assert validate(doc) != []


def test_digest_without_relpath_rejected():
    doc = make_template()
    doc["arms"][1]["intervention"]["artifact_sha256"] = "0" * 64
    assert validate(doc) != []


def test_arm_artifact_digest_mismatch_detected():
    doc = freeze_template()
    doc["arms"][1]["intervention"]["artifact_sha256"] = "0" * 64
    problems = validate(doc)
    assert any("digest mismatch" in p for p in problems)


def test_arm_artifact_missing_detected():
    doc = freeze_template()
    doc["arms"][1]["intervention"]["artifact_relpath"] = "tests/fixtures/does-not-exist.diff"
    doc["arms"][1]["intervention"]["artifact_sha256"] = "0" * 64
    problems = validate(doc)
    assert any("missing" in p or "digest" in p for p in problems)


def test_frozen_treatment_without_pinned_artifact_rejected():
    doc = freeze_template()
    doc["arms"][1]["intervention"]["artifact_relpath"] = None
    doc["arms"][1]["intervention"]["artifact_sha256"] = None
    problems = validate(doc)
    assert any("pinned artifact" in p for p in problems)


# ---------- harness pins ----------


@pytest.mark.parametrize(
    "field,bad",
    [
        ("mumei_demo_commit", "xyz"),
        ("mumei_demo_commit", None),
        ("verifier_binary_sha256", "z" * 64),
        ("model", ""),
        ("endpoint", ""),
        ("temperature", None),
        ("temperature", -0.1),
        ("temperature", 2.1),
        ("temperature", True),
    ],
)
def test_frozen_harness_pin_validation(field, bad):
    doc = freeze_template()
    doc["harness_pins"][field] = bad
    assert validate(doc) != []


def test_api_key_rule_exact_text():
    doc = make_template()
    doc["harness_pins"]["api_key_presence_rule"] = "record the key value"
    assert validate(doc) != []


# ---------- operational vs measurement outcome separation ----------


def test_operational_outcome_vocabularies_disjoint():
    overlap = set(cb.OPERATIONAL_FAILURE_STATES) & set(cb.MEASUREMENT_OUTCOME_STATES)
    assert overlap == set()


def test_not_measured_is_measurement_outcome_not_operational_failure():
    assert "not_measured" in cb.MEASUREMENT_OUTCOME_STATES
    assert "not_measured" not in cb.OPERATIONAL_FAILURE_STATES


@pytest.mark.parametrize("field", ["operational_failure_states", "measurement_outcome_states"])
def test_vocabulary_exactness(field):
    doc = make_template()
    doc["execution_rules"][field] = doc["execution_rules"][field][:-1]
    assert validate(doc) != []
    doc = make_template()
    doc["execution_rules"][field] = doc["execution_rules"][field] + ["invented_state"]
    assert validate(doc) != []


# ---------- retry ceiling ----------


def test_retry_ceiling_is_one():
    assert cb.MAX_WHOLE_ROUND_RETRIES == 1


@pytest.mark.parametrize("bad", [2, 3, -1, 1.5, "1", True])
def test_retry_max_out_of_bounds_rejected(bad):
    doc = make_template()
    doc["execution_rules"]["whole_round_retry_max"] = bad
    problems = validate(doc)
    assert any("whole_round_retry_max" in p for p in problems)


@pytest.mark.parametrize("ok", [0, 1])
def test_retry_max_bounds_accepted(ok):
    doc = make_template()
    doc["execution_rules"]["whole_round_retry_max"] = ok
    assert validate(doc) == []


def test_second_failure_terminal_state_exact():
    doc = make_template()
    doc["execution_rules"]["second_failure_terminal_state"] = "retry_anyway"
    assert validate(doc) != []


@pytest.mark.parametrize("bad", [0, -1, 1001, 1.5, "10", True])
def test_rounds_bounds(bad):
    doc = make_template()
    doc["execution_rules"]["rounds"] = bad
    assert validate(doc) != []


@pytest.mark.parametrize("flag", ["reclassification_prohibited", "outcome_extension_prohibited"])
def test_execution_flags_must_be_true(flag):
    doc = make_template()
    doc["execution_rules"][flag] = False
    assert validate(doc) != []


def test_frozen_requires_false_acceptance_definition():
    doc = freeze_template()
    doc["execution_rules"]["false_acceptance_definition"] = ""
    assert validate(doc) != []


# ---------- boundary / non-promotion ----------


def test_non_promotion_statements_exact_membership():
    doc = make_template()
    doc["boundary"]["non_promotion_statements"] = doc["boundary"]["non_promotion_statements"][:-1]
    assert validate(doc) != []


def test_non_promotion_weakening_detected():
    doc = make_template()
    statements = list(doc["boundary"]["non_promotion_statements"])
    statements[0] = "this is evidence of correctness"
    doc["boundary"]["non_promotion_statements"] = statements
    problems = validate(doc)
    assert any("non_promotion_statements" in p for p in problems)


def test_provider_determinism_must_be_false():
    doc = make_template()
    doc["boundary"]["provider_determinism_assumed"] = True
    assert validate(doc) != []


def test_human_adjudication_rule_exact():
    doc = make_template()
    doc["boundary"]["human_adjudication_rule"] = "machine verdicts are fine"
    assert validate(doc) != []


# ---------- artifact closure ----------


@pytest.mark.parametrize("field", ["preflight_required", "digest_pin_table_required", "capture_state_attribution_required"])
def test_closure_flags_must_be_true(field):
    doc = make_template()
    doc["artifact_closure"][field] = False
    assert validate(doc) != []


def test_pin_fields_exact():
    doc = make_template()
    doc["artifact_closure"]["pin_fields"] = ["path", "sha256"]
    assert validate(doc) != []


# ---------- amendment rules ----------


@pytest.mark.parametrize("field", ["pre_execution_only", "outcome_independence_required", "frozen_bytes_immutable"])
def test_amendment_flags_must_be_true(field):
    doc = make_template()
    doc["amendment_rules"][field] = False
    assert validate(doc) != []


def test_void_rules_exact():
    doc = make_template()
    doc["void_rules"] = []
    assert validate(doc) != []


# ---------- exact key sets ----------


@pytest.mark.parametrize(
    "path",
    [
        (),
        ("hypothesis",),
        ("cohort",),
        ("harness_pins",),
        ("execution_rules",),
        ("artifact_closure",),
        ("boundary",),
        ("amendment_rules",),
    ],
)
def test_extra_keys_rejected(path):
    doc = make_template()
    target = doc
    for key in path:
        target = target[key]
    target["invented_extra_key"] = 1
    assert validate(doc) != []


def test_missing_top_key_rejected():
    doc = make_template()
    del doc["boundary"]
    assert validate(doc) != []


# ---------- CLI ----------


def run_cli(*argv):
    return subprocess.run([sys.executable, str(SCRIPT), *argv], capture_output=True, text=True)


def test_cli_build_cohort_valid_json():
    result = run_cli("build-cohort", "--corpus-dir", str(CORPUS))
    assert result.returncode == 0
    doc = json.loads(result.stdout)
    assert doc["corpus_digest"]
    assert len(doc["corpus_entries"]) == 3


def test_cli_build_template_validates_clean():
    result = run_cli(
        "build-template", "--measurement-id", "test-measurement-1", "--corpus-dir", str(CORPUS)
    )
    assert result.returncode == 0
    doc = json.loads(result.stdout)
    assert doc["state"] == "template"
    assert cb.validate_preregistration(doc, ROOT, CORPUS) == []


def test_cli_validate_accepts_valid(tmp_path):
    doc = write_json(tmp_path / "prereg.json", freeze_template())
    result = run_cli("validate", "--input", str(doc), "--repo-root", str(ROOT), "--corpus-dir", str(CORPUS))
    assert result.returncode == 0, result.stdout
    assert json.loads(result.stdout)["outcome"] == "valid"


def test_cli_validate_rejects_invalid(tmp_path):
    doc = make_template()
    doc["boundary"]["provider_determinism_assumed"] = True
    path = write_json(tmp_path / "bad.json", doc)
    result = run_cli("validate", "--input", str(path), "--repo-root", str(ROOT))
    assert result.returncode == 1
    assert json.loads(result.stdout)["outcome"] == "invalid"


def test_cli_validate_rejects_duplicate_key_json(tmp_path):
    path = tmp_path / "dup.json"
    path.write_text('{"schema": "x", "schema": "y"}')
    result = run_cli("validate", "--input", str(path))
    assert result.returncode == 1
    assert "duplicate" in result.stdout


def test_cli_deterministic_output():
    first = run_cli("build-template", "--measurement-id", "test-measurement-1", "--corpus-dir", str(CORPUS))
    second = run_cli("build-template", "--measurement-id", "test-measurement-1", "--corpus-dir", str(CORPUS))
    assert first.stdout == second.stdout


# ---------- non-vacuity ----------


def test_validation_is_non_vacuous_on_random_doc():
    problems = cb.validate_preregistration({"schema": cb.SCHEMA}, ROOT, CORPUS)
    assert problems != []


def test_mutation_matrix_each_section():
    """Every validator section must actually fire on a targeted mutation."""
    doc = make_template()
    assert validate(doc) == []
    mutations = [
        lambda d: d.update(schema="wrong"),
        lambda d: d["cohort"].update(corpus_digest="0" * 64),
        lambda d: d["arms"].pop(0),
        lambda d: d["execution_rules"].update(whole_round_retry_max=5),
        lambda d: d["boundary"].update(provider_determinism_assumed=True),
        lambda d: d["artifact_closure"].update(preflight_required=False),
        lambda d: d["amendment_rules"].update(frozen_bytes_immutable=False),
        lambda d: d.update(void_rules=[]),
    ]
    for mutate in mutations:
        doc = make_template()
        mutate(doc)
        assert validate(doc) != [], mutate
