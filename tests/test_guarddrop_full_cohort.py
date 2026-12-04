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


BUCKET_OUTCOMES = {
    "false_acceptance": ("proven", "proven"),
    "both_right": ("refuted", "proven"),
    "false_positive": ("refuted", "refuted"),
    "inconclusive": ("inconclusive", "inconclusive"),
}


def _pinned_cases(measurement):
    rows = []
    for entry in measurement.get("cases") or []:
        bucket = entry.get("outcome_bucket", "inconclusive")
        b, f = BUCKET_OUTCOMES.get(bucket, ("inconclusive", "inconclusive"))
        rows.append({"id": entry.get("id"), "buggy": {"outcome": b}, "fixed": {"outcome": f}})
    return rows


def _write(tmp_path, measurement, audit):
    import hashlib
    mp = tmp_path / "m.json"
    ap = tmp_path / "a.json"
    ip = tmp_path / "i.json"
    rp = tmp_path / "r.json"
    rp.write_text(json.dumps({"runs": [_pinned_cases(measurement)]}))
    measurement = dict(measurement)
    measurement["benchmark_digest"] = hashlib.sha256(rp.read_bytes()).hexdigest()
    mp.write_text(json.dumps(measurement))
    ap.write_text(json.dumps(audit))
    ip.write_text(json.dumps({"schema": "mumei-demo.guarddrop-audit-input/v0", "label_free": True, "cases": []}))
    return mp, ip, ap, rp


class TestDecisionRule:
    def test_criterion_met_with_margin(self, tmp_path):
        # 4/5 FA survival, 0/2 BR survival — margin 0.8 >= 0.40
        cases = [_measured_case(f"fa{i}", "false_acceptance", [_surv_row()]) for i in range(4)]
        cases.append(_measured_case("fa4", "false_acceptance", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}]))
        cases += [_measured_case(f"br{i}", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}]) for i in range(2)]
        audits = [{"case_id": f"fa{i}", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0} for i in range(4)]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["outcome"] == "pre-registered criterion met"
        assert "never" in out["trust_boundary"]

    def test_criterion_not_met_small_margin(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases += [_measured_case(f"br{i}", "both_right", [_surv_row()]) for i in range(2)]
        audits = [{"case_id": c, "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0} for c in ("fa0", "br0", "br1")]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["outcome"] == "pre-registered criterion not met"
        assert "report-only exploratory" in out["outcome_reason"]

    def test_not_established_when_no_both_right_derivable(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases.append({"id": "br0", "outcome_bucket": "both_right", "status": "coverage_not_derivable", "reason": "x"})
        audits = [{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0}]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["outcome"] == "not_established"

    def test_equivalent_survivor_is_not_weakness(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        audits = [{"case_id": "fa0", "outcome": "contract-equivalent", "probe": "unsat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0}]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        row = [c for c in out["cases"] if c["case_id"] == "fa0"][0]
        assert row["survival_indicator"] == 0
        assert row["contract_equivalent"] == 1
        assert out["bucket_detail"]["false_acceptance"]["equivalent_only_cases"] == 1

    def test_coverage_not_derivable_excluded_from_denominators(self, tmp_path):
        cases = [{"id": "fa0", "outcome_bucket": "false_acceptance", "status": "coverage_not_derivable", "reason": "x"}]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit([]))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["bucket_detail"]["false_acceptance"]["measured"] == 0
        assert out["rates"]["false_acceptance"] is None

    def test_label_in_audit_fails_closed(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        audits = [{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0, "outcome_bucket": "false_acceptance"}]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"
        assert "label" in out["reason"]

    def test_audit_not_label_blind_fails_closed(self, tmp_path):
        mp, ip, ap, rp = _write(tmp_path, _measurement([]), _audit([], label_blind=False))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"

    def test_wrong_measurement_schema_fails_closed(self, tmp_path):
        m = _measurement([])
        m["schema"] = "wrong/v9"
        mp, ip, ap, rp = _write(tmp_path, m, _audit([]))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"

    def test_outcome_vocabulary_never_supported(self, tmp_path):
        mp, ip, ap, rp = _write(tmp_path, _measurement([]), _audit([]))
        out = join_mod.join(mp, ip, ap, rp)
        # the OUTCOME field uses the pinned weak-evidence vocabulary only
        assert out.get("outcome") in (None, "pre-registered criterion met", "pre-registered criterion not met", "not_established")
        assert out["report_only"] is True

    def test_audit_row_drop_attack_fails_closed(self, tmp_path):
        # removing an audit row could flip met/not met — coverage exactness
        # catches it before any verdict is computed
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit([]))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"
        assert "coverage" in out["reason"]

    def test_extra_audit_row_fails_closed(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        audits = [
            {"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0},
            {"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "y", "op": "guard-drop-conjunct", "at": 5},
        ]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"

    def test_label_rewrite_attack_fails_closed(self, tmp_path):
        # rewriting a measurement bucket label never survives pinned verification
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit([{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0}]))
        # rewrite: claim fa0 is both_right in the measurement while pinned says false_acceptance
        m = json.loads(mp.read_text())
        m["cases"][0]["outcome_bucket"] = "both_right"
        mp.write_text(json.dumps(m))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"
        assert "divergence" in out["reason"]

    def test_digest_mismatch_fails_closed(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row()])]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit([{"case_id": "fa0", "outcome": "weakness-by-omission", "probe": "sat", "mutant": "x", "op": "guard-drop-conjunct", "at": 0}]))
        m = json.loads(mp.read_text())
        m["benchmark_digest"] = "f" * 64
        mp.write_text(json.dumps(m))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"
        assert "digest" in out["reason"]

    def test_unstable_survivor_counts_as_inconclusive_not_weakness(self, tmp_path):
        cases = [_measured_case("fa0", "false_acceptance", [_surv_row(stable="unstable")])]
        cases += [_measured_case("br0", "both_right", [{"op": "guard-drop-conjunct", "mutant": "x", "at": 0, "end": 1, "replacement": "a", "outcome": "killed"}])]
        audits = [{"case_id": "fa0", "outcome": "inconclusive", "probe": "not_applicable", "mutant": "x", "op": "guard-drop-conjunct", "at": 0}]
        mp, ip, ap, rp = _write(tmp_path, _measurement(cases), _audit(audits))
        out = join_mod.join(mp, ip, ap, rp)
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
        assert audit_mod.z3_implication_probe([], "x > 5", "||", kept_clause="x > 0")["outcome"] == "contract-equivalent"
        assert audit_mod.z3_implication_probe([], "x > 0", "||", kept_clause="x > 5")["outcome"] == "weakness-by-omission"

    def test_disjunct_independent_vars_weakness(self):
        assert audit_mod.z3_implication_probe([], "limit < 0", "||", kept_clause="offset < 0")["outcome"] == "weakness-by-omission"

    def test_outcome_vocabulary(self):
        probe = audit_mod.z3_implication_probe(["x > 5"], "x > 0", "&&")
        assert probe["outcome"] in ("weakness-by-omission", "contract-equivalent", "inconclusive")


class TestLabelBlindPipeline:
    def test_extract_strips_labels(self, tmp_path):
        import extract_guarddrop_audit_input as ex
        m = _measurement([_measured_case("c1", "false_acceptance", [_surv_row()])])
        mp = tmp_path / "m.json"
        mp.write_text(json.dumps(m))
        # benchmark cases unavailable in unit context — extraction skips missing
        out = ex.extract(mp, [])
        assert out["schema"] == "mumei-demo.guarddrop-audit-input/v0"

    def test_audit_rejects_non_audit_input_schema(self, tmp_path):
        ip = tmp_path / "i.json"
        ip.write_text(json.dumps({"schema": "wrong/v9", "cases": []}))
        out = audit_mod.audit(ip)
        assert out["status"] == "not_established"
        assert "label-free" in out["reason"] or "schema" in out["reason"]

    def test_audit_rejects_label_in_input(self, tmp_path):
        ip = tmp_path / "i.json"
        ip.write_text(json.dumps({"schema": "mumei-demo.guarddrop-audit-input/v0", "label_free": True, "cases": [{"case_id": "x", "outcome_bucket": "false_acceptance", "rows": []}]}))
        out = audit_mod.audit(ip)
        assert out["status"] == "not_established"
        assert "label" in out["reason"]

    def test_join_rejects_label_in_audit_input(self, tmp_path):
        mp, ip, ap, rp = _write(tmp_path, _measurement([]), _audit([]))
        ip.write_text(json.dumps({"schema": "mumei-demo.guarddrop-audit-input/v0", "label_free": True, "cases": [], "outcome_bucket": "x"}))
        out = join_mod.join(mp, ip, ap, rp)
        assert out["status"] == "not_established"

    def test_dotted_operand_inconclusive(self):
        pytest.importorskip("z3")
        probe = audit_mod.z3_implication_probe(["a.x > 0"], "b.x > 0", "&&")
        assert probe["outcome"] == "inconclusive"
        assert "collision" in probe["reason"] or "dotted" in probe["reason"]

    def test_dropped_clause_with_dotted_operand_inconclusive(self):
        pytest.importorskip("z3")
        probe = audit_mod.z3_implication_probe([], "obj.field < 5", "||", kept_clause="x > 0")
        assert probe["outcome"] == "inconclusive"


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
