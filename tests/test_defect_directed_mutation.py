"""Tests for the defect-directed mutation-sensitivity measurement (mumei-demo#549)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import measure_defect_directed_mutation as dd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ARTIFACT = ROOT / "proofs" / "mutation-survival" / "defect-directed-sensitivity.json"


# ---------- operator unit tests ----------

class TestDefectDirectedOperators:
    def test_guard_drop_disjunct_both_sides(self):
        muts = dd.defect_directed_mutants("body: { if a < 0 || b < 0 { x } else { y } }")
        drops = [m for m in muts if m["op"] == "guard-drop-disjunct"]
        texts = {dd.apply_span("body: { if a < 0 || b < 0 { x } else { y } }", m) for m in drops}
        assert any("if a < 0 {" in t for t in texts)
        assert any("if b < 0 {" in t for t in texts)

    def test_guard_drop_conjunct(self):
        body = "body: { if a > 0 && b > 0 { x } else { y } }"
        muts = dd.defect_directed_mutants(body)
        assert any(m["op"] == "guard-drop-conjunct" for m in muts)

    def test_boundary_decrement_and_zero_inject(self):
        muts = dd.defect_directed_mutants("body: { x + 5 }")
        ops = {(m["op"], m["replacement"]) for m in muts}
        assert ("boundary-decrement", "4") in ops
        assert ("zero-inject", "0") in ops

    def test_zero_constant_not_zero_injected(self):
        muts = dd.defect_directed_mutants("body: { x + 0 }")
        assert not any(m["op"] == "zero-inject" for m in muts)

    def test_no_duplicates_no_noops(self):
        body = "body: { if a < 0 || a < 0 { x } else { y } }"
        muts = dd.defect_directed_mutants(body)
        texts = [dd.apply_span(body, m) for m in muts]
        assert len(texts) == len(set(texts))
        assert all(t != body for t in texts)

    def test_operators_do_not_depend_on_outcome_labels(self):
        # acceptance: operator selection must never rely on outcome labels —
        # the function signature takes only a body string and is pure
        body = "body: { if a < 1 || b < 2 { x } else { y } }"
        assert dd.defect_directed_mutants(body) == dd.defect_directed_mutants(body)
        import inspect
        assert list(inspect.signature(dd.defect_directed_mutants).parameters) == ["body"]

    def test_composite_expressions_not_rewritten(self):
        # guard-drop only rewrites simple comparisons; composite stays untouched
        body = "body: { if f(x) > 0 && g(y) < 1 { x } else { y } }"
        muts = dd.defect_directed_mutants(body)
        assert not any(m["op"] == "guard-drop-conjunct" for m in muts)


# ---------- cohort selection ----------

class TestCohortSelection:
    def _by_id(self):
        cases = {}
        buckets = {"false_acceptance": 5, "both_right": 49, "false_positive": 12, "inconclusive": 5}
        pair = {"false_acceptance": ("proven", "proven"), "both_right": ("refuted", "proven"),
                "false_positive": ("refuted", "refuted"), "inconclusive": ("inconclusive", "inconclusive")}
        idx = 0
        for bucket, n in buckets.items():
            for i in range(n):
                cid = f"C{idx:03d}"
                b, f = pair[bucket]
                cases[cid] = {"id": cid, "buggy": {"outcome": b}, "fixed": {"outcome": f}}
                idx += 1
        return cases

    def test_every_false_acceptance_selected(self):
        selected, coverage = dd.select_cohort(self._by_id())
        fa = [cid for cid, c in self._by_id().items() if c["buggy"]["outcome"] == "proven"]
        assert all(cid in selected for cid in fa)
        assert coverage["false_acceptance"]["selected"] == 5
        assert coverage["false_acceptance"]["coverage_note"] is None

    def test_incomplete_coverage_visible(self):
        selected, coverage = dd.select_cohort(self._by_id())
        assert coverage["both_right"]["selected"] == 10
        assert coverage["both_right"]["bucket_total"] == 49
        assert "incomplete coverage" in coverage["both_right"]["coverage_note"]

    def test_deterministic_sorted_order(self):
        s1, _ = dd.select_cohort(self._by_id())
        s2, _ = dd.select_cohort(self._by_id())
        assert s1 == s2 == sorted(s1)


# ---------- malformed input / fail-closed ----------

class TestFailClosed:
    def test_malformed_benchmark_json(self, tmp_path):
        bad = tmp_path / "bad.json"
        bad.write_text("{not json")
        report = dd.build_report(bad, [], "mumei", 30, 24)
        assert report["status"] == "not_established"
        assert "malformed" in report["reason"] or "unreadable" in report["reason"]

    def test_missing_benchmark_file(self, tmp_path):
        report = dd.build_report(tmp_path / "absent.json", [], "mumei", 30, 24)
        assert report["status"] == "not_established"

    def test_flipped_outcome_shape_detected(self, tmp_path):
        # outcome structure malformed: buggy/fixed not dicts
        doc = {"runs": [[{"id": "X1", "buggy": "proven", "fixed": "refuted"}]]}
        path = tmp_path / "outcomes.json"
        path.write_text(json.dumps(doc))
        report = dd.build_report(path, [], "mumei", 30, 24)
        assert report["status"] == "not_established"
        assert "outcome" in report["reason"]

    def test_malformed_runs_shape(self, tmp_path):
        path = tmp_path / "outcomes.json"
        path.write_text(json.dumps({"runs": {"not": "a list"}}))
        report = dd.build_report(path, [], "mumei", 30, 24)
        assert report["status"] == "not_established"

    def test_missing_contract_source(self, tmp_path):
        import run_contract_bench as cb
        cases, _ = cb.load_cases()
        bench_case = next(c for c in cases if c["id"] == "PY03-D05")
        oc = {"id": "X1", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"}, "contract": {}}
        entry = dd.measure_case(bench_case, oc, "mumei", 30, 24, tmp_path)
        assert entry["status"] == "not_established"
        assert "missing contract" in entry["reason"]

    def test_missing_reference_ports(self, tmp_path):
        doc = {"runs": [[{"id": "ZZZ", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"},
                          "contract": {"requires": ["true"], "ensures": ["true"]}}]]}
        path = tmp_path / "outcomes.json"
        path.write_text(json.dumps(doc))
        report = dd.build_report(path, [], "mumei", 30, 24)
        case = [c for c in report["cases"] if c["id"] == "ZZZ"]
        assert case and case[0]["status"] == "not_established"
        assert "reference ports missing" in case[0]["reason"]

    def test_no_mutants_is_not_established_never_clean(self, tmp_path, monkeypatch):
        import run_contract_bench as cb
        cases, _ = cb.load_cases()
        bench_case = next(c for c in cases if c["id"] == "PY03-D05")
        monkeypatch.setattr(dd, "defect_directed_mutants", lambda body: [])
        oc = {"id": "X1", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"},
              "contract": {"requires": "true", "ensures": "true"}}
        entry = dd.measure_case(bench_case, oc, "mumei", 30, 24, tmp_path)
        assert entry["status"] == "not_established"
        assert "never a kill" in entry["reason"]


# ---------- measurement semantics with stubbed verifier ----------

class TestMeasurementSemantics:
    def _real_case(self):
        import run_contract_bench as cb
        cases, errors = cb.load_cases()
        assert not errors
        return next(c for c in cases if c["id"] == "PY03-D05")

    def _stubbed_case(self, tmp_path, monkeypatch, verdicts):
        bench_case = self._real_case()
        oc = {"id": "PY03-D05", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"},
              "contract": {"requires": "true", "ensures": "true"},
              "vacuity_control": {"outcome": "vacuous"}}
        it = iter(verdicts)
        monkeypatch.setattr(dd, "verify_text_correct", lambda *a, **k: next(it))
        return dd.measure_case(bench_case, oc, "mumei", 30, 24, tmp_path)

    def test_invalid_not_in_denominators(self, tmp_path, monkeypatch):
        verdicts = [{"outcome": "killed"}, {"outcome": "invalid", "reason": "timeout"},
                    {"outcome": "survived"}, {"outcome": "invalid", "reason": "x"},
                    {"outcome": "killed"}, {"outcome": "killed"}, {"outcome": "killed"}]
        entry = self._stubbed_case(tmp_path, monkeypatch, verdicts)
        assert entry["killed"] + entry["survived"] + entry["invalid"] == len(entry["rows"])
        denom_check = entry["killed"] + entry["survived"]
        assert abs(entry["mutation_score"] - entry["killed"] / denom_check) < 1e-9

    def test_all_invalid_is_not_established(self, tmp_path, monkeypatch):
        verdicts = [{"outcome": "invalid", "reason": "timeout"}] * 10
        entry = self._stubbed_case(tmp_path, monkeypatch, verdicts)
        assert entry["status"] == "not_established"
        assert entry["mutation_score"] is None

    def test_timeout_tracked_separately(self, tmp_path, monkeypatch):
        verdicts = [{"outcome": "invalid", "reason": "timeout"}, {"outcome": "killed"}] + [{"outcome": "killed"}] * 8
        entry = self._stubbed_case(tmp_path, monkeypatch, verdicts)
        assert entry["timeouts"] >= 1
        assert entry["invalid"] >= 1

    def test_truncation_visible(self, tmp_path, monkeypatch):
        monkeypatch.setattr(dd, "verify_text_correct", lambda *a, **k: {"outcome": "killed"})
        bench_case = self._real_case()
        oc = {"id": "PY03-D05", "buggy": {"outcome": "proven"}, "fixed": {"outcome": "proven"},
              "contract": {"requires": "true", "ensures": "true"}}
        entry = dd.measure_case(bench_case, oc, "mumei", 30, 2, tmp_path)  # cap 2 < mutants
        assert entry.get("truncated") is True
        assert "truncated" in entry["coverage_note"]

    def test_per_operator_attribution(self, tmp_path, monkeypatch):
        verdicts = [{"outcome": "killed"}, {"outcome": "survived"}] * 5
        entry = self._stubbed_case(tmp_path, monkeypatch, verdicts)
        assert entry["per_operator"]
        total = sum(sum(v.values()) for v in entry["per_operator"].values())
        assert total == len(entry["rows"])


# ---------- verdict parsing ----------

class TestVerdictParsing:
    def test_success_is_survived(self, tmp_path, monkeypatch):
        import subprocess
        class FakeProc:
            stdout = json.dumps({"status": "success"})
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
        assert dd.verify_text_correct("mumei", "x", 5, tmp_path)["outcome"] == "survived"

    def test_failed_is_killed(self, tmp_path, monkeypatch):
        import subprocess
        class FakeProc:
            stdout = json.dumps({"status": "failed"})
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
        assert dd.verify_text_correct("mumei", "x", 5, tmp_path)["outcome"] == "killed"

    def test_timeout_is_invalid_not_killed(self, tmp_path, monkeypatch):
        import subprocess
        def boom(*a, **k):
            raise subprocess.TimeoutExpired(cmd="x", timeout=5)
        monkeypatch.setattr(subprocess, "run", boom)
        v = dd.verify_text_correct("mumei", "x", 5, tmp_path)
        assert v["outcome"] == "invalid" and v["reason"] == "timeout"

    def test_unparseable_is_invalid(self, tmp_path, monkeypatch):
        import subprocess
        class FakeProc:
            stdout = "not json"
        monkeypatch.setattr(subprocess, "run", lambda *a, **k: FakeProc())
        assert dd.verify_text_correct("mumei", "x", 5, tmp_path)["outcome"] == "invalid"


# ---------- artifact positive controls (committed measurement) ----------

@pytest.mark.skipif(not ARTIFACT.exists(), reason="measurement artifact not yet generated")
class TestCommittedArtifact:
    def test_artifact_has_kill_and_survival_rows(self):
        d = json.loads(ARTIFACT.read_text())
        outcomes = [r["outcome"] for c in d["cases"] for r in c.get("rows", [])]
        assert "killed" in outcomes, "positive control: at least one kill honestly present"
        assert "survived" in outcomes, "positive control: at least one survival honestly present"

    def test_artifact_denominators_visible(self):
        d = json.loads(ARTIFACT.read_text())
        for bucket, agg in d["bucket_separation"].items():
            assert "killed" in agg and "survived" in agg and "invalid" in agg and "cases" in agg

    def test_artifact_digest_pinned(self):
        import hashlib
        d = json.loads(ARTIFACT.read_text())
        actual = hashlib.sha256((ROOT / "proofs/results/llm-contract-openai__gpt-6-luna.json").read_bytes()).hexdigest()
        assert d["benchmark_digest"] == actual

    def test_analysis_doc_denominators_match_artifact(self):
        # regression prevention for the 5/6-vs-5/5 denominator mismatch the
        # review caught: the doc's cohort coverage claims must match the artifact
        doc_text = (ROOT / "docs/analysis/2026-12-06-defect-directed-mutation-sensitivity-remeasurement.md").read_text()
        # the pinned doc is the live superseding re-measurement record; the frozen
        # 2026-12-04 original keeps its historical denominators verbatim and is
        # superseded (never rewritten) whenever the benchmark outcomes move
        d = json.loads(ARTIFACT.read_text())
        inc = d["cohort_coverage"]["inconclusive"]
        assert f"inconclusive {inc['selected']}/{inc['bucket_total']}" in doc_text
        fa = d["cohort_coverage"]["false_acceptance"]
        assert f"false_acceptance complete ({fa['selected']}/{fa['bucket_total']})" in doc_text
        br = d["cohort_coverage"]["both_right"]
        assert f"both_right {br['selected']}/{br['bucket_total']}" in doc_text
        fp = d["cohort_coverage"]["false_positive"]
        assert f"false_positive {fp['selected']}/{fp['bucket_total']}" in doc_text

    def test_false_acceptance_coverage_complete(self):
        d = json.loads(ARTIFACT.read_text())
        fa = d["cohort_coverage"].get("false_acceptance", {})
        assert fa.get("selected") == fa.get("bucket_total")
