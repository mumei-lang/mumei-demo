"""Tests for the full-cohort guard-drop validation slice (mumei-demo#554)."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import audit_guarddrop_survivors as audit_mod  # noqa: E402
import join_guarddrop_decision as join_mod  # noqa: E402
import measure_guarddrop_full_cohort as measure_mod  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _measurement(cases):
    return {
        "schema": "mumei-demo.guarddrop-full-cohort-measurement/v0",
        "benchmark_digest": "0" * 64,
        "cases": cases,
    }


def _audit(rows, label_blind=True):
    return {
        "schema": "mumei-demo.guarddrop-equivalence-audit/v0",
        "label_blind": label_blind,
        "survivor_audit": rows,
    }


def _measured_case(cid, bucket, rows):
    return {
        "id": cid, "outcome_bucket": bucket, "status": "measured",
        "guarddrop_mutants": len(rows),
        "rows": rows,
    }


def _surv_row(at=0, end=10, stable="stable"):
    return {
        "op": "guard-drop-conjunct", "mutant": "x", "at": at, "end": end,
        "replacement": "a > 0", "outcome": "survived", "stability": stable,
    }


def _write(tmp_path, measurement, audit):
    mp = tmp_path / "m.json"
    ap = tmp_path / "a.json"
    rp = tmp_path / "r.json"
    mp.write_text(json.dumps(measurement))
    ap.write_text(json.dumps(audit))
    rp.write_text(json.dumps({"runs": [[]]}))
    return mp, ap, rp


class TestDecisionRule:
    def test_criterion_met_with_margin(self, tmp_path):
        # 4/5 FA survival, 0/2 BR survival — margin 0.8 >= 0.40
        cases = [_measured_case(f"fa{i}", "false_acceptance", [_surv_row()]) for i in range(4)]
        cases.append(_measured_case("fa4", "false_acceptance", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}]))
        cases += [_measured_case(f"br{i}", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}]) for i in range(2)]
        audits = [{"case_id": f"fa{i}", "outcome": "weakness-by-omission", "probe": "sat"} for i in range(4)]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        assert out["outcome"] == "pre-registered criterion met"
        assert "never" in out["trust_boundary"]

    def test_criterion_not_met_small_margin(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases += [_measured_case(f"br{i}", "both_right", [_surv_row()]) for i in range(2)]
        audits = [{"case_id": c, "outcome": "weakness-by-omission", "probe": "sat"} for c in ("fa0", "br0", "br1")]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        assert out["outcome"] == "pre-registered criterion not met"
        assert "report-only exploratory" in out["outcome_reason"]

    def test_not_established_when_no_both_right_derivable(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases.append({"id": "br0", "outcome_bucket": "both_right", "status": "coverage_not_derivable", "reason": "x"})
        audits = [{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat"}]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        assert out["outcome"] == "not_established"

    def test_equivalent_survivor_is_not_weakness(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        audits = [{"case_id": "fa0", "outcome": "contract-equivalent", "probe": "unsat"}]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        row = [c for c in out["cases"] if c["case_id"] == "fa0"][0]
        assert row["survival_indicator"] == 0
        assert row["contract_equivalent"] == 1
        assert out["bucket_detail"]["false_acceptance"]["equivalent_only_cases"] == 1

    def test_coverage_not_derivable_excluded_from_denominators(self, tmp_path):
        cases = [{"id": "fa0", "outcome_bucket": "false_acceptance", "status": "coverage_not_derivable", "reason": "x"}]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit([]))
        out = join_mod.join(mp, ap, rp)
        assert out["bucket_detail"]["false_acceptance"]["measured"] == 0
        assert out["rates"]["false_acceptance"] is None

    def test_label_in_audit_fails_closed(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        audits = [{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "outcome_bucket": "false_acceptance"}]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        assert out["status"] == "not_established"
        assert "label" in out["reason"]

    def test_audit_not_label_blind_fails_closed(self, tmp_path):
        mp, ap, rp = _write(tmp_path, _measurement([]), _audit([], label_blind=False))
        out = join_mod.join(mp, ap, rp)
        assert out["status"] == "not_established"

    def test_wrong_measurement_schema_fails_closed(self, tmp_path):
        m = _measurement([])
        m["schema"] = "wrong/v9"
        mp, ap, rp = _write(tmp_path, m, _audit([]))
        out = join_mod.join(mp, ap, rp)
        assert out["status"] == "not_established"

    def test_outcome_vocabulary_never_supported(self, tmp_path):
        mp, ap, rp = _write(tmp_path, _measurement([]), _audit([]))
        out = join_mod.join(mp, ap, rp)
        # the OUTCOME field uses the pinned weak-evidence vocabulary only
        assert out.get("outcome") in (None, "pre-registered criterion met", "pre-registered criterion not met", "not_established")
        assert out["report_only"] is True

    def test_unstable_survivor_counts_as_inconclusive_not_weakness(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row(stable="unstable")])]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        audits = [{"case_id": "fa0", "outcome": "inconclusive", "probe": "not_applicable"}]
        mp, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ap, rp)
        row = [c for c in out["cases"] if c["case_id"] == "fa0"][0]
        assert row["survival_indicator"] == 0
        assert row["inconclusive"] == 1


class TestZ3Probe:
    @pytest.fixture(autouse=True)
    def _require_z3(self):
        pytest.importorskip("z3")

    def test_entailed_drop_is_equivalent(self):
        # x > 5 entails x > 0 — dropping x > 0 from (x > 5 && x > 0) preserves semantics
        probe = audit_mod.z3_implication_probe(["x > 5"], "x > 0", "&&")
        assert probe["outcome"] == "contract-equivalent"

    def test_independent_drop_is_weakness(self):
        probe = audit_mod.z3_implication_probe(["x > 5"], "y > 0", "&&")
        assert probe["outcome"] == "weakness-by-omission"

    def test_unparseable_clause_inconclusive(self):
        probe = audit_mod.z3_implication_probe(["x > 5"], "f(x) > 0", "&&")
        assert probe["outcome"] == "inconclusive"

    def test_disjunct_direction_weaker_kept_is_equivalent(self):
        # x > 0 || x > 5 collapses to x > 0 — keeping the weaker disjunct
        # preserves semantics; keeping the stronger one does not
        assert audit_mod.z3_implication_probe(["x > 0"], "x > 5", "||")["outcome"] == "contract-equivalent"
        assert audit_mod.z3_implication_probe(["x > 5"], "x > 0", "||")["outcome"] == "weakness-by-omission"

    def test_disjunct_independent_vars_weakness(self):
        assert audit_mod.z3_implication_probe(["offset < 0"], "limit < 0", "||")["outcome"] == "weakness-by-omission"

    def test_outcome_vocabulary(self):
        probe = audit_mod.z3_implication_probe(["x > 5"], "x > 0", "&&")
        assert probe["outcome"] in ("weakness-by-omission", "contract-equivalent", "inconclusive")


class TestMeasurementStructure:
    def test_guarddrop_ops_pinned(self):
        assert measure_mod.GUARDDROP_OPS == {"guard-drop-disjunct", "guard-drop-conjunct"}

    def test_stability_count_fixed(self):
        assert measure_mod.STABILITY_REVERIFICATIONS == 2

    def test_operators_reuse_553_harness(self):
        import inspect
        import measure_defect_directed_mutation as dd
        # the full-cohort slice must reuse the #553 operator implementation
        # unchanged — never a reimplementation that could drift
        assert measure_mod.dd is dd
        assert callable(dd.defect_directed_mutants)

    def test_timeout_default_preregistered(self):
        parser = measure_mod.build_parser()
        args = parser.parse_args([])
        assert args.timeout == 30


class TestArtifacts:
    def test_measurement_artifact_schema(self):
        path = ROOT / "proofs" / "mutation-survival" / "guarddrop-full-cohort-measurement.json"
        if not path.is_file():
            pytest.skip("measurement artifact not yet generated")
        doc = json.loads(path.read_text())
        assert doc["schema"] == "mumei-demo.guarddrop-full-cohort-measurement/v0"
        assert doc["report_only"] is True

    def test_complete_cohort_coverage(self):
        path = ROOT / "proofs" / "mutation-survival" / "guarddrop-full-cohort-measurement.json"
        if not path.is_file():
            pytest.skip("measurement artifact not yet generated")
        doc = json.loads(path.read_text())
        assert len(doc["cases"]) == 71

    def test_audit_artifact_label_free(self):
        path = ROOT / "proofs" / "mutation-survival" / "guarddrop-equivalence-audit.json"
        if not path.is_file():
            pytest.skip("audit artifact not yet generated")
        text = path.read_text()
        assert "outcome_bucket" not in text
        doc = json.loads(text)
        assert doc["label_blind"] is True

    def test_decision_artifact_vocabulary(self):
        path = ROOT / "proofs" / "mutation-survival" / "guarddrop-validation-decision.json"
        if not path.is_file():
            pytest.skip("decision artifact not yet generated")
        doc = json.loads(path.read_text())
        assert doc["outcome"] in ("pre-registered criterion met", "pre-registered criterion not met", "not_established")
