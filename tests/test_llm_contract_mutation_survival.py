"""Tests for scripts/measure_llm_contract_mutation_survival.py (mumei-demo#512)."""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load_module():
    spec = importlib.util.spec_from_file_location(
        "measure_llm_contract_mutation_survival",
        ROOT / "scripts" / "measure_llm_contract_mutation_survival.py",
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture()
def mod():
    return load_module()


def outcome_case(case_id="X-01", buggy="refuted", fixed="proven", requires="true", ensures="r >= 0"):
    return {
        "id": case_id,
        "specimen": "spec",
        "language": "python",
        "case_hash": "abc",
        "buggy": {"outcome": buggy},
        "fixed": {"outcome": fixed},
        "contract": {"requires": requires, "ensures": ensures},
        "vacuity_control": {"outcome": "refuted"},
    }


def write_results(tmp_path, cases):
    path = tmp_path / "results.json"
    path.write_text(json.dumps({"runs": [cases]}))
    return path


def test_outcome_bucket_mapping(mod):
    assert mod.outcome_bucket(outcome_case(buggy="refuted", fixed="proven")) == "both_right"
    assert mod.outcome_bucket(outcome_case(buggy="proven", fixed="proven")) == "false_acceptance"
    assert mod.outcome_bucket(outcome_case(buggy="refuted", fixed="refuted")) == "false_positive"
    assert mod.outcome_bucket(outcome_case(buggy="inconclusive", fixed="proven")) == "inconclusive"


def test_outcome_bucket_unknown_values_fail_closed(mod):
    assert mod.outcome_bucket(outcome_case(buggy="flipped-label", fixed="proven")) == "not_established"
    assert mod.outcome_bucket(outcome_case(buggy="refuted", fixed=None)) == "not_established"
    assert mod.outcome_bucket(outcome_case(buggy="", fixed="")) == "not_established"


def test_malformed_results_file_never_clean(mod, tmp_path):
    bad = tmp_path / "results.json"
    bad.write_text("{ not json")
    report = mod.build_report(bad, [], "mumei", 5, 3, 2)
    assert report["status"] == "not_established"
    assert "clean" in report["reason"]


def test_missing_runs_fail_closed(mod, tmp_path):
    path = tmp_path / "results.json"
    path.write_text(json.dumps({"runs": []}))
    assert mod.build_report(path, [], "mumei", 5, 3, 2)["status"] == "not_established"
    path.write_text(json.dumps({"runs": ["not-a-list"]}))
    assert mod.build_report(path, [], "mumei", 5, 3, 2)["status"] == "not_established"


def test_malformed_case_entry_fail_closed(mod, tmp_path):
    path = write_results(tmp_path, [{"no_id": True}])
    report = mod.build_report(path, [], "mumei", 5, 3, 2)
    assert report["status"] == "not_established"
    assert "malformed" in report["reason"]


def test_missing_reference_ports_not_established(mod, tmp_path):
    path = write_results(tmp_path, [outcome_case("MISSING-01")])
    report = mod.build_report(path, [], "mumei", 5, 3, 2)
    entry = report["cases"][0]
    assert entry["status"] == "not_established"
    assert "missing" in entry["reason"]


def test_missing_contract_source_fails_closed(mod, tmp_path):
    case = outcome_case("C-01")
    del case["contract"]["ensures"]
    bench_case = {
        "id": "C-01", "atom": "f", "prelude": "",
        "ports": {"fixed": ""}, "language": "python",
    }
    import unittest.mock as mock
    with mock.patch.object(mod.cb, "split_port", return_value=("", "", "body")), \
         mock.patch.object(mod.cb, "contract_header", return_value="h"):
        entry = mod.measure_case(bench_case, case, "mumei", 5, 4, tmp_path)
    assert entry["status"] == "not_established"
    assert "fails closed" in entry["reason"]


def test_verify_text_survived_and_killed(mod, tmp_path):
    # simulate verifier outcomes via a fake binary script
    fake = tmp_path / "fake_mumei"
    fake.write_text(
        "#!/usr/bin/env python3\n"
        "import json, sys\n"
        "status = 'verified' if 'good' in open(sys.argv[2]).read() else 'failed'\n"
        "print(json.dumps({'status': status}))\n"
    )
    fake.chmod(0o755)
    good = mod.verify_text(str(fake), "good body", 5, tmp_path)
    bad = mod.verify_text(str(fake), "bad body", 5, tmp_path)
    assert good["outcome"] == "survived"
    assert bad["outcome"] == "killed"


def test_verify_text_unparseable_is_invalid(mod, tmp_path):
    fake = tmp_path / "fake_mumei"
    fake.write_text("#!/usr/bin/env python3\nprint('noise')\n")
    fake.chmod(0o755)
    verdict = mod.verify_text(str(fake), "anything", 5, tmp_path)
    assert verdict["outcome"] == "invalid"


def test_verify_text_runs_in_isolated_cwd(mod, tmp_path):
    # cross_spec hygiene: verification must not write into the repo cwd
    fake = tmp_path / "fake_mumei"
    fake.write_text("#!/usr/bin/env python3\nimport json; print(json.dumps({'status': 'verified'}))\n")
    fake.chmod(0o755)
    mod.verify_text(str(fake), "x", 5, tmp_path)
    assert not (ROOT / "probe.mm").exists()


def test_stratified_selection_covers_all_buckets(mod, tmp_path):
    cases = [
        outcome_case("A-01", "refuted", "proven"),
        outcome_case("A-02", "refuted", "proven"),
        outcome_case("B-01", "proven", "proven"),
        outcome_case("C-01", "refuted", "refuted"),
    ]
    path = write_results(tmp_path, cases)
    # max-cases 3 without stratification (sorted ids) would miss B and C buckets;
    # build_report must select one per bucket before filling. We can't run real
    # verification here, so check via bucket coverage of selection indirectly:
    # all selected cases surface as case entries regardless of verification.
    report = mod.build_report(path, [], "mumei", 1, 3, 1)
    ids = [c["id"] for c in report["cases"]]
    assert len(ids) == 3
    buckets = {next(x for x in cases if x["id"] == i)["buggy"]["outcome"] for i in ids}
    assert "proven" in buckets  # false_acceptance bucket is covered


def test_trust_boundary_in_report(mod, tmp_path):
    path = write_results(tmp_path, [outcome_case("T-01")])
    report = mod.build_report(path, [], "mumei", 1, 1, 1)
    boundary = report["trust_boundary"]
    assert "not semantic equivalence" in boundary
    assert "never recomputed or re-judged" in boundary
    assert report["report_only"] is True
    assert report["benchmark_digest"]


def test_committed_artifact_is_honest_shape():
    artifact = ROOT / "proofs" / "mutation-survival" / "llm-contract-survival.json"
    doc = json.loads(artifact.read_text())
    assert doc["schema"] == "mumei-demo.llm-contract-mutation-survival/v0"
    assert doc["report_only"] is True
    assert "false_acceptance" in doc["bucket_separation"]
    # corrected interpretation (mumei-demo#553): the verdict parser expected status
    # 'verified' but the verifier emits 'success' — survivors would have been
    # misclassified as invalid, so survived==0 aggregates are not_established,
    # never evidence of absence. the machine-readable caveat is mandatory.
    assert "interpretation_caveat" in doc
    assert "not_established" in doc["interpretation_caveat"]
    assert "never" in doc["interpretation_caveat"] or "not evidence" in doc["interpretation_caveat"] or "evidence of absence" in doc["interpretation_caveat"]
    # vacuity control outcomes stay distinct and visible per case
    for case in doc["cases"]:
        assert case["vacuity_control"] in {"refuted", "proven", "inconclusive", "not_established"}
