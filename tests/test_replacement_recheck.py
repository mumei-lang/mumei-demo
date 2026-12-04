"""Negative-control and positive tests for the replacement implementation re-check lane."""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import measure_replacement_recheck as meas  # noqa: E402

VENDORED = Path(__file__).resolve().parent.parent / "proofs" / "replacement_recheck" / "vendored"


def mirror_vendored(tmp_path: Path) -> Path:
    target = tmp_path / "vendored"
    shutil.copytree(VENDORED, target)
    return target


def mutate_json(bundle: Path, name: str, fn) -> None:
    path = bundle / name
    doc = json.loads(path.read_text(encoding="utf-8"))
    fn(doc)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def refresh_pin(bundle: Path, name: str) -> None:
    """Re-pin a mutated file so tests can isolate harness logic from digest failure."""
    import hashlib
    pin_path = bundle / "PINNED_SOURCE.json"
    pin = json.loads(pin_path.read_text())
    for entry in pin["files"]:
        if entry["path"] == name:
            data = (bundle / name).read_bytes()
            entry["sha256"] = hashlib.sha256(data).hexdigest()
            entry["bytes"] = len(data)
    pin_path.write_text(json.dumps(pin, indent=2) + "\n")


class TestPinnedSourceValidation:
    def test_real_vendored_inputs_validate(self) -> None:
        problems: list[str] = []
        inputs = meas.load_vendored(problems)
        assert inputs is not None and not problems

    def test_digest_mismatch_fails_closed(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        p = bundle / "replacement_fixture.json"
        p.write_text(p.read_text() + " ", encoding="utf-8")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        problems: list[str] = []
        assert meas.load_vendored(problems) is None
        assert any("digest mismatch" in p for p in problems)

    def test_unpinned_extra_file_fails_closed(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        (bundle / "injected.json").write_text("{}")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        problems: list[str] = []
        assert meas.load_vendored(problems) is None
        assert any("unpinned" in p for p in problems)

    def test_witness_manifest_exemption_is_exact_name_only(self, tmp_path, monkeypatch) -> None:
        # baseline_defect_witnesses.json is exempt as a separate-lane pin manifest,
        # but the exemption must never generalize to lookalike or additional files
        bundle = mirror_vendored(tmp_path)
        (bundle / "baseline_defect_witnesses_extra.json").write_text("{}")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        problems: list[str] = []
        assert meas.load_vendored(problems) is None
        assert any("unpinned" in p for p in problems)

    def test_missing_required_entry_fails_closed(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        pin = json.loads((bundle / "PINNED_SOURCE.json").read_text())
        pin["files"] = [f for f in pin["files"] if f["path"] != "llm_contract_benchmark.json"]
        (bundle / "PINNED_SOURCE.json").write_text(json.dumps(pin, indent=2) + "\n")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        problems: list[str] = []
        assert meas.load_vendored(problems) is None
        assert any("missing from PINNED_SOURCE" in p for p in problems)

    def test_traversal_path_in_pin_fails_closed(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        pin = json.loads((bundle / "PINNED_SOURCE.json").read_text())
        pin["files"].append({"path": "../../../etc/passwd", "sha256": "0" * 64, "bytes": 1})
        (bundle / "PINNED_SOURCE.json").write_text(json.dumps(pin, indent=2) + "\n")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        problems: list[str] = []
        meas.load_vendored(problems)
        assert any("unsafe path" in p for p in problems)


class FakeVerify:
    """Scripted verify_text replacement: outcomes keyed on call order per row.

    Per row the harness calls control, buggy, fixed in that order; rows are
    processed in sorted key order, so a flat script is deterministic.
    """

    def __init__(self, control="refuted", buggy="refuted", fixed="proven"):
        self.script = {"control": control, "buggy": buggy, "fixed": fixed}
        self._cycle: list[str] = []

    def __call__(self, mumei_bin, text, timeout):
        if not self._cycle:
            self._cycle = ["control", "buggy", "fixed"]
        phase = self._cycle.pop(0)
        outcome = self.script[phase]
        if outcome == "proven":
            return {"outcome": "proven", "status": "success", "diagnostics": []}
        if outcome == "refuted":
            if phase == "control":
                return {"outcome": "inconclusive", "status": "failed",
                        "diagnostics": [{"atom": "a", "code": "failed", "message": "Verification Error: Spec contradiction in atom 'a': ensures clause 1 is inconsistent with requires"}]}
            return {"outcome": "refuted", "status": "failed",
                    "diagnostics": [{"atom": "a", "code": "failed", "message": "Verification Error: Postcondition not met"}]}
        return {"outcome": "inconclusive", "status": "failed", "failure_kind": "inconclusive", "diagnostics": []}


def run_with_fake(monkeypatch, fake) -> dict:
    monkeypatch.setattr(meas, "verify_text", fake)
    return meas.measure(sys.executable, "primary", "0" * 40)


class TestClassificationSemantics:
    def test_strict_resolution_only_when_all_conditions_hold(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify(control="refuted", buggy="refuted", fixed="proven"))
        agg = report["aggregation"]
        assert agg["false_acceptance_resolution"] == 3
        assert agg["regression"] == 0

    def test_fixed_not_proven_is_never_resolution(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify(control="refuted", buggy="refuted", fixed="refuted"))
        agg = report["aggregation"]
        assert agg["false_acceptance_resolution"] == 0
        assert agg["over_strengthening_indicator"] == 3
        assert agg["regression"] == 23

    def test_vacuity_control_proven_means_not_established(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify(control="proven", buggy="refuted", fixed="proven"))
        agg = report["aggregation"]
        assert agg["false_acceptance_resolution"] == 0
        assert agg["not_established"] == 26

    def test_contradiction_control_without_buggy_witness_not_established(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify(control="refuted", buggy="proven", fixed="proven"))
        agg = report["aggregation"]
        assert agg["false_acceptance_resolution"] == 0
        assert agg["not_established"] == 26

    def test_baseline_labels_verbatim_never_overwritten(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify())
        benchmark = json.loads((VENDORED / "llm_contract_benchmark.json").read_text())
        bench = {(c["id"], c["run"]): c for c in benchmark["cases"]}
        for row in report["rows"]:
            b = bench[(row["id"], row["run"])]
            assert row["baseline_buggy_outcome_verbatim"] == b["buggy_outcome"]
            assert row["baseline_fixed_outcome_verbatim"] == b["fixed_outcome"]
            assert "post_replacement_buggy_outcome" in row
            assert "buggy_outcome" not in row
            assert "fixed_outcome" not in row

    def test_namespaced_post_fields_present(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify())
        for row in report["rows"]:
            assert row["post_replacement_buggy_outcome"] in ("proven", "refuted", "inconclusive")
            assert row["post_replacement_fixed_outcome"] in ("proven", "refuted", "inconclusive")


class TestBinaryProvenance:
    def test_missing_source_commit_is_integrity_failure(self, monkeypatch) -> None:
        report = run_with_fake_commitless(monkeypatch)
        assert report["measurement_integrity"] == "fail"
        assert any("source commit not established" in p for p in report["problems"])

    def test_malformed_source_commit_is_integrity_failure(self, monkeypatch) -> None:
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "not-a-commit")
        assert report["measurement_integrity"] == "fail"

    def test_status_meaning_discloses_non_semantic_nature(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify())
        assert "never a semantic outcome claim" in report["status_meaning"]


def run_with_fake_commitless(monkeypatch) -> dict:
    monkeypatch.setattr(meas, "verify_text", FakeVerify())
    return meas.measure(sys.executable, "primary")


class TestCohortIntegrity:
    def test_cohort_mixing_flipping_justified_fails_denominator(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        def m(doc):
            rows = doc if isinstance(doc, list) else doc["rows"]
            for r in rows:
                if r.get("iteration_justified"):
                    r["iteration_justified"] = False
                    break
        mutate_json(bundle, "measurement_rows_derived.json", m)
        refresh_pin(bundle, "measurement_rows_derived.json")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["measurement_integrity"] == "fail"
        assert any("denominator" in p for p in report["problems"])

    def test_malformed_fixture_keys_fail_closed_not_crash(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        def m(doc):
            doc["replacements"][0]["id"] = "NO-SUCH-CASE"
        mutate_json(bundle, "replacement_fixture.json", m)
        refresh_pin(bundle, "replacement_fixture.json")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["measurement_integrity"] == "fail"

    def test_missing_replacement_is_not_established_not_hidden(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        def m(doc):
            doc["replacements"] = [
                r for r in doc["replacements"]
                if not (r.get("id") == "TS03-D09" and r.get("run") == 1)
            ]
        mutate_json(bundle, "replacement_fixture.json", m)
        refresh_pin(bundle, "replacement_fixture.json")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["measurement_integrity"] == "pass"
        assert report["aggregation"]["rows_measured"] == 26
        missing = next(r for r in report["rows"] if r["id"] == "TS03-D09" and r["run"] == 1)
        assert missing["classification"] == "not_established"
        assert "missing replacement" in missing["classification_reason"]

    def test_fixed_port_digest_mismatch_is_not_established_not_hidden(self, tmp_path, monkeypatch) -> None:
        bundle = mirror_vendored(tmp_path)
        def m(doc):
            row = next(c for c in doc["cases"] if c["id"] == "TS03-D09" and c["run"] == 1)
            row["reference_fixed_mm_sha256"] = "0" * 64
        mutate_json(bundle, "llm_contract_benchmark.json", m)
        refresh_pin(bundle, "llm_contract_benchmark.json")
        monkeypatch.setattr(meas, "VENDORED", bundle)
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["measurement_integrity"] == "pass"
        assert report["aggregation"]["rows_measured"] == 26
        row = next(r for r in report["rows"] if r["id"] == "TS03-D09" and r["run"] == 1)
        assert row["classification"] == "not_established"
        assert "digest mismatch" in row["classification_reason"]

    def test_auxiliary_cohort_never_enters_primary(self, monkeypatch) -> None:
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        aux = meas.measure(sys.executable, "auxiliary", "0" * 40)
        assert aux["aggregation"]["cohort"] == "auxiliary"
        assert aux["aggregation"]["rows_measured"] == 4
        primary = meas.measure(sys.executable, "primary", "0" * 40)
        assert primary["aggregation"]["rows_measured"] == 26


class TestSubstitutionIntegrity:
    def test_only_clause_lines_change(self) -> None:
        import re
        fixture = json.loads((VENDORED / "replacement_fixture.json").read_text())
        rep = next(r for r in fixture["replacements"] if r["id"] == "GO03-D06" and r["run"] == 1)
        atom = rep["atoms"][0]
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        rendered, _ = meas.substitute_contract(text, atom["name"], atom["requires"], atom["ensures"])
        def strip(t):
            t = re.sub(r"^\s*requires:.*;\s*$", "R;", t, flags=re.M)
            return re.sub(r"^\s*ensures:.*;\s*$", "E;", t, flags=re.M)
        assert strip(rendered) == strip(text)
        assert rendered.split("body:", 1)[1] == text.split("body:", 1)[1]

    def test_compatibility_catches_param_mutation(self) -> None:
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        problems = meas.check_compatibility(text, "rotateHandler", [{"name": "wrong"}], [])
        assert problems

    def test_compatibility_catches_atom_name_mutation(self) -> None:
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        problems = meas.check_compatibility(text, "mutatedName", [{"name": "epoch"}], [])
        assert any("atom name mismatch" in p for p in problems)


class TestExecutionTimePortInvariant:
    def _write_port_tree(self, root: Path, mutate: bool = False) -> None:
        text = (
            "struct S {\n    x: i64,\n}\n\n"
            "atom f(x: i64) -> i64\n"
            "    requires: true;\n"
            "    ensures: result == x;\n"
            "    body: {\n        x\n    }\n"
        )
        mutated = text.replace("requires: true;", "requires: x != 0;")
        for index in range(71):
            directory = root / "proofs" / "lang" / "specimen" / f"CASE{index:02d}"
            directory.mkdir(parents=True)
            (directory / "buggy.mm").write_text(text)
            (directory / "fixed.mm").write_text(mutated if mutate and index == 0 else text)

    def test_current_reference_tree_satisfies_header_invariant(self) -> None:
        assert meas.validate_reference_port_pairs() == []

    def test_header_mismatch_fails_closed_at_runtime(self, tmp_path, monkeypatch) -> None:
        self._write_port_tree(tmp_path, mutate=True)
        monkeypatch.setattr(meas, "REPO_ROOT", tmp_path)
        monkeypatch.setattr(meas, "PROOFS_ROOT", tmp_path / "proofs")
        problems = meas.validate_reference_port_pairs()
        assert any("prelude/struct/header differ" in problem for problem in problems)

    def test_missing_port_pair_fails_closed_at_runtime(self, tmp_path, monkeypatch) -> None:
        self._write_port_tree(tmp_path)
        (tmp_path / "proofs" / "lang" / "specimen" / "CASE00" / "buggy.mm").unlink()
        monkeypatch.setattr(meas, "REPO_ROOT", tmp_path)
        monkeypatch.setattr(meas, "PROOFS_ROOT", tmp_path / "proofs")
        assert any("buggy.mm missing" in problem for problem in meas.validate_reference_port_pairs())


class TestSubstitutionNegativeControls:
    def test_body_tampering_is_rejected_by_invariant_check(self) -> None:
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        rendered = text.replace("sessions: 0 }", "sessions: 1 }", 1)
        assert not meas.substitution_preserves_invariants(text, rendered)

    def test_prelude_tampering_is_rejected_by_invariant_check(self) -> None:
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        rendered = "/* injected */\n" + text
        assert not meas.substitution_preserves_invariants(text, rendered)

    def test_struct_mutation_is_rejected_by_compatibility_check(self) -> None:
        fixture = json.loads((VENDORED / "replacement_fixture.json").read_text())
        rep = next(r for r in fixture["replacements"] if r["id"] == "GO03-D06" and r["run"] == 1)
        atom = rep["atoms"][0]
        atom = dict(atom, struct_defs=[atom["struct_defs"][0].replace("sessions: i64", "sessions: i32")])
        port_dir = meas.find_port("GO03-D06")
        text = (port_dir / "fixed.mm").read_text()
        problems = meas.check_compatibility(text, atom["name"], atom["params"], atom["struct_defs"])
        assert any("struct definitions mismatch" in problem for problem in problems)


class TestSolverFailureAndDeterminism:
    def test_operational_solver_failure_is_not_established(self, monkeypatch) -> None:
        def failed_verify(mumei_bin, text, timeout):
            return {"outcome": "inconclusive", "status": "verifier startup failed (OSError)",
                    "failure_kind": "environment_failure", "diagnostics": []}
        monkeypatch.setattr(meas, "verify_text", failed_verify)
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["aggregation"]["not_established"] == 26
        assert all("solver operational failure" in row["classification_reason"] for row in report["rows"])

    def test_solver_timeout_is_not_established(self, monkeypatch) -> None:
        def timeout_verify(mumei_bin, text, timeout):
            return {"outcome": "inconclusive", "status": "timeout",
                    "failure_kind": "budget_exhausted", "diagnostics": []}
        monkeypatch.setattr(meas, "verify_text", timeout_verify)
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["aggregation"]["not_established"] == 26
        assert all("solver operational failure" in row["classification_reason"] for row in report["rows"])

    def test_substitution_failure_row_uses_report_schema_fields(self, monkeypatch) -> None:
        monkeypatch.setattr(meas, "substitute_contract", lambda *args: None)
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        report = meas.measure(sys.executable, "primary", "0" * 40)
        assert report["aggregation"]["not_established"] == 26
        assert all("classification_reason" in row and "reason" not in row for row in report["rows"])

    def test_manifest_and_report_are_deterministic(self, monkeypatch) -> None:
        monkeypatch.setattr(meas, "verify_text", FakeVerify())
        first = meas.measure(sys.executable, "primary", "0" * 40)
        second = meas.measure(sys.executable, "primary", "0" * 40)
        assert first == second

    def test_manifest_discloses_consumption_time_buggy_pin(self, monkeypatch) -> None:
        report = run_with_fake(monkeypatch, FakeVerify())
        assert report["pins"]["port_digest_basis"]["buggy_mm"].startswith("consumption-time pin")
        assert report["pins"]["mumei_demo_commit"]
        assert set(report["pins"]["vendored_inputs"]) == set(meas.REQUIRED_VENDORED)


class TestCommittedMeasurementReport:
    def test_committed_report_matches_denominator_preregistration(self) -> None:
        report = json.loads((Path(__file__).resolve().parent.parent / "proofs/replacement_recheck/measurement_report.json").read_text())
        agg = report["aggregation"]
        assert agg["rows_measured"] == 26
        assert agg["baseline_fa_rows"] == 3
        assert agg["baseline_correct_rows"] == 23
        assert agg["not_established"] + agg["regression"] + agg["correct_behavior_retained"] + agg["not_resolved"] + agg["false_acceptance_resolution"] + agg["over_strengthening_indicator"] == 26

    def test_report_schema_freezes_manifest_and_merged_column_ban(self) -> None:
        root = Path(__file__).resolve().parent.parent / "proofs/replacement_recheck"
        schema = json.loads((root / "measurement_report.schema.json").read_text())
        assert schema["properties"]["schema"]["const"] == "mumei-demo.replacement-implementation-recheck/v0"
        assert schema["properties"]["frozen_cohort_keys"]["properties"]["primary"]["maxItems"] == 26
        row_not = schema["properties"]["rows"]["items"]["not"]
        assert {"required": ["buggy_outcome"]} in row_not["anyOf"]
        assert {"required": ["fixed_outcome"]} in row_not["anyOf"]

    def test_all_pins_present_and_wellformed(self) -> None:
        report = json.loads((Path(__file__).resolve().parent.parent / "proofs/replacement_recheck/measurement_report.json").read_text())
        assert len(report["pins"]["ports"]) == 26
        for key, pins in report["pins"]["ports"].items():
            assert len(pins["buggy_mm_sha256"]) == 64
            assert len(pins["fixed_mm_sha256"]) == 64
        assert len(report["pins"]["mumei_binary"]["sha256"]) == 64
        # every row carries rendered artifact digests — outcomes traceable to exact bytes
        for row in report["rows"]:
            if row["classification"] != "not_established" or "rendered_buggy_sha256" in row:
                assert len(row.get("rendered_buggy_sha256", "")) == 64
                assert len(row.get("rendered_fixed_sha256", "")) == 64
