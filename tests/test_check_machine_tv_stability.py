from __future__ import annotations

import json
import subprocess

from scripts import check_machine_tv_stability as stability


def report(false_acceptance=False):
    native = {"outcome": "accepted" if false_acceptance else "source_refuted"}
    return {
        "schema_version": "mumei-demo.machine-tv-bench/v1",
        "cases": [{"id": "SOL01-D01", "buggy": {"z3": {"outcome": "refuted"}, "native": native}, "fixed": {"z3": {"outcome": "proven"}, "native": {"outcome": "accepted"}}}],
        "summary": {"native": {"buggy": {"outcomes": {}}, "fixed": {"outcomes": {}}}},
    }


def diff(**summary_overrides):
    summary = {
        "cases_compared": 1,
        "input_changes": [],
        "missing_in_base": [],
        "missing_in_repeat": [],
        "outcome_transitions": {},
        "unresolved_group_transitions": {},
        "stage_result_changes": 0,
        "stage_changes": 0,
        **summary_overrides,
    }
    return {"summary": summary}


def test_clean_repeat_has_no_stability_failures():
    assert stability.stability_failures(diff(), report(), report()) == []


def test_outcome_and_unresolved_group_transitions_fail():
    failures = stability.stability_failures(
        diff(outcome_transitions={"accepted->inconclusive": 1}, unresolved_group_transitions={"assurance->inconclusive": 1}),
        report(), report(),
    )
    assert any("accepted->inconclusive" in failure for failure in failures)
    assert any("assurance->inconclusive" in failure for failure in failures)


def test_same_outcome_diagnostic_drift_fails():
    failures = stability.stability_failures(diff(diagnostic_changes=1), report(), report())
    assert failures == ["diagnostic changes: 1"]


def test_input_missing_and_stage_result_changes_fail():
    failures = stability.stability_failures(
        diff(input_changes=[{"id": "A"}], missing_in_repeat=["A"], stage_result_changes=1),
        report(), report(),
    )
    assert len(failures) == 3
    assert "input identity changed" in failures[0]
    assert "case presence changed" in failures[1]
    assert "stage result changes" in failures[2]


def test_timing_only_difference_does_not_fail():
    assert stability.stability_failures(diff(stage_changes=3), report(), report()) == []


def test_false_acceptance_is_failure_independent_of_outcome_transition():
    failures = stability.stability_failures(diff(), report(False), report(True))
    assert failures == ["repeat false acceptance count is 1"]


def test_positive_control_fixed_native_drift_fails():
    base = report()
    repeat = report()
    repeat["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
    failures = stability.stability_failures(diff(), base, repeat)
    assert failures == [
        "repeat positive control SOL01-D01 fixed is source=proven/native=inconclusive, "
        "expected source=proven/native=accepted"
    ]


def test_positive_control_negative_outcome_and_source_outcome_are_checked():
    doc = report()
    doc["cases"][0]["buggy"]["native"]["outcome"] = "inconclusive"
    failures = stability.stability_failures(diff(), doc, report())
    assert failures == [
        "base positive control SOL01-D01 buggy is source=refuted/native=inconclusive, "
        "expected source=refuted/native=source_refuted"
    ]

    doc = report()
    doc["cases"][0]["fixed"]["z3"]["outcome"] = "inconclusive"
    failures = stability.stability_failures(diff(), doc, report())
    assert failures == [
        "base positive control SOL01-D01 fixed is source=inconclusive/native=accepted, "
        "expected source=proven/native=accepted"
    ]


def test_positive_control_missing_case_fails():
    empty = report()
    empty["cases"] = []
    failures = stability.stability_failures(diff(), empty, report())
    assert failures == ["base positive control SOL01-D01 is missing"]


def test_pins_cover_gap_cases_and_positive_control():
    pins = stability.load_pins()
    for case_id in (
        "GO01-D05", "RS01-D04", "RS03-D02", "PY02-D02", "GO01-D04", "PY02-D08", "RS03-D03", "GO01-D02", "PY02-D05",
        "SOL01-D01",
    ):
        assert case_id in pins["cases"], case_id


def test_summary_is_bounded_and_not_a_verdict(tmp_path):
    path = tmp_path / "summary.md"
    doc = diff(stage_changes=1)
    doc["stage_changes"] = [{"stage_differences": {"build": {"base_status": "ok", "repeat_status": "ok"}}}]
    stability.write_summary(path, doc, [])
    text = path.read_text()
    assert "not a proof grade" in text
    assert "Diagnostic changes: 0" in text
    assert "Timing-only stage differences: 1" in text
    assert "loadavg" not in text and "environment" not in text
    json.dumps(diff())


def toolchain(z3_version="4.14.1.0"):
    return {
        "status": "observed",
        "observation": {
            "schema_version": "mumei.native-toolchain-observation/v1",
            "host": {"os": "linux", "arch": "x86_64", "family": "unix"},
            "solvers": {"z3": {"binding": "linked", "version": z3_version}},
            "llvm": {"binding": "linked", "version": "17.0.6"},
            "target_triple": "x86_64-pc-linux-gnu",
            "link": {"driver": "cc", "driver_version": "11.4.0", "driver_target": "x86_64-linux-gnu",
                     "linker": "gnu-ld", "linker_version": "2.38"},
        },
    }


def valid_report(case_id="SOL01-D01"):
    return {
        "schema_version": "mumei-demo.machine-tv-bench/v1",
        "recorded_at": "2026-01-01T00:00:00+00:00",
        "toolchain": toolchain(),
        "cases": [{
            "id": case_id,
            "case_hash": "same",
            "source_hash": "same",
            "buggy": {"z3": {"outcome": "refuted"}, "native": {"outcome": "source_refuted", "reason": "refuted", "stages": {}}},
            "fixed": {"z3": {"outcome": "proven"}, "native": {"outcome": "accepted", "reason": "checked", "stages": {}}},
        }],
        "summary": {"native": {"buggy": {"outcomes": {"accepted": 0}}, "fixed": {"outcomes": {"accepted": 1}}}},
    }




def pins_for_valid_report():
    return {
        "schema": "mumei-demo.machine-tv-stability-pins/v1",
        "aggregate": {"fixed_native": {"accepted": 1}, "buggy_native": {"source_refuted": 1}, "false_acceptance": 0},
        "unpinned_cases": {},
        "cases": {"SOL01-D01": {"buggy": ["refuted", "source_refuted"], "fixed": ["proven", "accepted"]}},
    }

def test_main_writes_repeat_artifacts_for_stable_reports(monkeypatch, tmp_path, capsys):
    def fake_run(binary, output, jobs, timeout):
        output.write_text(json.dumps(valid_report()))

    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", str(tmp_path)]) == 0
    assert (tmp_path / "machine_tv_base.json").is_file()
    assert (tmp_path / "machine_tv_repeat.json").is_file()
    diff_doc = json.loads((tmp_path / "machine_tv_diff.json").read_text())
    assert diff_doc["summary"]["verdict_changes"] == 0
    assert "not a proof grade" in (tmp_path / "summary.md").read_text()
    assert '"failures": []' in capsys.readouterr().out


def test_main_returns_failure_when_repeat_outcome_changes(monkeypatch, tmp_path):
    def fake_run(binary, output, jobs, timeout):
        doc = valid_report()
        if output.name == "machine_tv_repeat.json":
            doc["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
        output.write_text(json.dumps(doc))

    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", str(tmp_path)]) == 1
    assert "accepted->inconclusive" in (tmp_path / "machine_tv_diff.json").read_text()


def test_main_returns_failure_when_positive_control_is_stably_not_accepted(monkeypatch, tmp_path, capsys):
    def fake_run(binary, output, jobs, timeout):
        doc = valid_report()
        doc["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
        output.write_text(json.dumps(doc))

    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", str(tmp_path)]) == 1
    diff_doc = json.loads((tmp_path / "machine_tv_diff.json").read_text())
    assert diff_doc["summary"]["outcome_transitions"] == {}
    assert diff_doc["summary"]["verdict_changes"] == 0
    assert "positive control SOL01-D01 fixed" in capsys.readouterr().out


def test_toolchain_identity_drift_fails_without_timing_noise():
    failures = stability.stability_failures(
        diff(toolchain_identity={"matches": False, "unavailable": [], "changed_fields": ["solvers.z3.version"], }),
        report(), report(),
    )
    assert failures == ["toolchain identity changed: solvers.z3.version"]


def test_toolchain_identity_unavailable_fails_explicitly():
    failures = stability.stability_failures(
        diff(toolchain_identity={"matches": False, "unavailable": ["repeat"], "changed_fields": []}),
        report(), report(),
    )
    assert failures == ["toolchain identity unavailable: repeat"]


def test_main_returns_failure_when_repeat_toolchain_identity_changes(monkeypatch, tmp_path):
    def fake_run(binary, output, jobs, timeout):
        doc = valid_report()
        if output.name == "machine_tv_repeat.json":
            doc["toolchain"] = toolchain("4.8.12.0")
        output.write_text(json.dumps(doc))

    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", str(tmp_path)]) == 1
    diff_doc = json.loads((tmp_path / "machine_tv_diff.json").read_text())
    assert diff_doc["summary"]["toolchain_identity"]["changed_fields"] == ["solvers.z3.version"]
    assert diff_doc["summary"]["stage_result_changes"] == 0
    assert diff_doc["summary"]["stage_changes"] == 0


def test_main_returns_failure_when_repeat_diagnostic_reason_changes(monkeypatch, tmp_path):
    def fake_run(binary, output, jobs, timeout):
        doc = valid_report()
        if output.name == "machine_tv_repeat.json":
            doc["cases"][0]["fixed"]["native"]["reason"] = "different diagnostic"
        output.write_text(json.dumps(doc))

    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", str(tmp_path)]) == 1
    diff_doc = json.loads((tmp_path / "machine_tv_diff.json").read_text())
    assert diff_doc["summary"]["diagnostic_changes"] == 1
    assert "Diagnostic changes: 1" in (tmp_path / "summary.md").read_text()


def test_run_benchmark_runs_full_corpus_and_raises_on_failure(monkeypatch):
    calls = []

    def fake_run(cmd, cwd, capture_output, text):
        calls.append(cmd)
        return type("Proc", (), {"returncode": 1, "stdout": "", "stderr": "failed"})()

    monkeypatch.setattr(stability.subprocess, "run", fake_run)
    try:
        stability.run_benchmark("/fake/mumei", stability.REPO_ROOT / "out.json", 2, 30)
    except RuntimeError as exc:
        assert "failed" in str(exc)
    else:
        raise AssertionError("expected failure")
    cmd = calls[0]
    assert "--only" not in cmd  # full 71-case corpus: per-case pinning needs every case
    assert "--jobs" in cmd and "2" in cmd and "--timeout" in cmd and "30" in cmd


def test_stage_status_difference_is_not_reported_as_timing_only():
    doc = diff(stage_changes=1)
    doc["stage_changes"] = [{
        "id": "A",
        "variant": "fixed",
        "stage_differences": {"build": {"base_status": "ok", "repeat_status": "failed"}},
    }]
    assert stability.stability_failures(doc, report(), report()) == []
    assert stability.timing_only_stage_changes(doc) == 0
    doc["stage_changes"][0]["stage_differences"]["build"]["repeat_status"] = "ok"
    assert stability.timing_only_stage_changes(doc) == 1


def test_same_outcome_diagnostic_change_is_not_an_outcome_transition():
    doc = diff(outcome_transitions={"inconclusive->inconclusive": 1},
               unresolved_group_transitions={"inconclusive->inconclusive": 1})
    assert stability.stability_failures(doc, report(), report()) == []
    assert stability.changed_transitions({"accepted->inconclusive": 1, "inconclusive->inconclusive": 2}) == {
        "accepted->inconclusive": 1,
    }


def test_main_resolves_relative_output_dir_before_child_runs(monkeypatch, tmp_path):
    seen = []

    def fake_run(binary, output, jobs, timeout):
        seen.append(output)
        output.write_text(json.dumps(valid_report()))

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(stability, "run_benchmark", fake_run)
    monkeypatch.setattr(stability, "load_pins", pins_for_valid_report)
    assert stability.main(["--mumei-bin", "/fake/mumei", "--output-dir", "relative-out"]) == 0
    assert all(path.is_absolute() for path in seen)
    assert (tmp_path / "relative-out/machine_tv_diff.json").is_file()


def test_stability_step_runs_after_existing_integration_validation_with_always_condition():
    workflow = (stability.REPO_ROOT / ".github/workflows/integration.yml").read_text()
    assert workflow.index("Run integrated demo scenarios") < workflow.index("Check focused machine-TV repeat stability")
    assert workflow.index("Check planner selection-policy regression") < workflow.index("Check focused machine-TV repeat stability")
    assert workflow.index("Check separate record model and execution evidence") < workflow.index("Check focused machine-TV repeat stability")
    assert "- name: Build mumei\n        id: build-mumei" in workflow
    assert "- name: Check focused machine-TV repeat stability\n        if: always() && steps.build-mumei.outcome == 'success'" in workflow
    assert 'if [ ! -x "$MUMEI_BIN" ]; then' in workflow
    assert 'echo "machine-TV stability environment failure: built mumei binary is missing or not executable" >&2\n            exit 1' in workflow


def pins_fixture():
    return {
        "schema": "mumei-demo.machine-tv-stability-pins/v1",
        "aggregate": {"fixed_native": {"accepted": 1}, "buggy_native": {"source_refuted": 1}, "false_acceptance": 0},
        "unpinned_cases": {},
        "cases": {"SOL01-D01": {"buggy": ["refuted", "source_refuted"], "fixed": ["proven", "accepted"]}},
    }


def test_exact_pin_match_has_no_failures():
    assert stability.pin_failures(report(), pins_fixture(), "base") == []


def test_pin_mismatch_reports_case_and_tuple():
    broken = report()
    broken["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
    failures = stability.pin_failures(broken, pins_fixture(), "base")
    assert any(
        "pin mismatch SOL01-D01 fixed" in failure and "pinned source=proven/native=accepted" in failure
        for failure in failures
    ), failures


def test_missing_pinned_case_fails():
    failures = stability.pin_failures({"cases": []}, pins_fixture(), "repeat")
    assert any("missing 1 pinned cases" in failure for failure in failures)


def test_unpinned_case_mismatch_is_skipped_per_case_but_counted_in_aggregate():
    pins = pins_fixture()
    pins["unpinned_cases"] = {"SOL01-D01": "load-dependent flakiness observed 2026-11-29"}
    broken = report()
    broken["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
    failures = stability.pin_failures(broken, pins, "base")
    assert not any("pin mismatch" in failure for failure in failures)
    assert any("aggregate fixed accepted: 0, pinned 1" in failure for failure in failures)


def test_aggregate_count_drift_fails_without_case_level_assertion():
    pins = pins_fixture()
    pins["cases"] = {}
    pins["aggregate"]["fixed_native"] = {"accepted": 53}
    failures = stability.pin_failures(report(), pins, "base")
    assert failures == ["base aggregate fixed accepted: 1, pinned 53"]


def test_stability_failures_includes_pins_when_provided():
    broken = report()
    broken["cases"][0]["fixed"]["native"]["outcome"] = "inconclusive"
    without = stability.stability_failures(diff(), report(), report())
    with_pins = stability.stability_failures(diff(), broken, broken, pins_fixture())
    assert without == []
    assert any("pin mismatch SOL01-D01" in failure for failure in with_pins)


def test_committed_pins_file_is_valid_and_complete():
    pins = stability.load_pins()
    assert pins["schema"] == "mumei-demo.machine-tv-stability-pins/v1"
    assert len(pins["cases"]) == 71
    for case_id, variants in pins["cases"].items():
        for variant in ("buggy", "fixed"):
            assert len(variants[variant]) == 2, (case_id, variant)
    fixed = pins["aggregate"]["fixed_native"]
    assert sum(fixed.values()) == 71
    assert sum(pins["aggregate"]["buggy_native"].values()) == 71
    # After the solver-budget-escalation realignment (mumei#1571): PY02-D08
    # and RS03-D03 are accepted, while GO02-D01 moved from
    # machine_outside_profile to inconclusive.  After the exact Int
    # re-encoding fallback (mumei#1591): TS02-D05 is accepted, leaving
    # GO02-D01 as the sole inconclusive case.
    assert fixed["accepted"] == 58
    assert fixed["source_recheck_refuted"] == 10
    assert fixed["source_outside_profile"] == 2
    assert fixed.get("machine_outside_profile", 0) == 0
    assert fixed["inconclusive"] == 1
    assert pins["aggregate"]["buggy_native"] == {
        "source_outside_profile": 2, "source_refuted": 69,
    }
    assert pins["aggregate"]["false_acceptance"] == 0


def _extract_cross_machine_compare_script() -> str:
    workflow = (stability.REPO_ROOT / ".github/workflows/machine-tv-cross-machine.yml").read_text(encoding="utf-8")
    lines = workflow.splitlines()
    step_idx = next(
        i for i, line in enumerate(lines)
        if line.strip() == "- name: Compare outcome tuples across machines"
    )
    run_idx = next(
        i for i in range(step_idx + 1, len(lines))
        if lines[i].lstrip().startswith("run: |")
    )
    run_indent = len(lines[run_idx]) - len(lines[run_idx].lstrip())
    body: list[str] = []
    content_indent: int | None = None
    for line in lines[run_idx + 1:]:
        if not line.strip():
            body.append("")
            continue
        indent = len(line) - len(line.lstrip())
        if indent <= run_indent:
            break
        if content_indent is None:
            content_indent = indent
        body.append(line[content_indent:])
    return "\n".join(body) + "\n"


def test_cross_machine_workflow_scopes_rust_cache_by_matrix_os():
    workflow = (stability.REPO_ROOT / ".github/workflows/machine-tv-cross-machine.yml").read_text(encoding="utf-8")
    assert "uses: Swatinem/rust-cache@v2" in workflow
    assert "shared-key: release-z3-4.14.1-${{ matrix.os }}" in workflow


def test_cross_machine_compare_succeeds_for_two_matching_legs(tmp_path):
    for os_name, glibc in (("ubuntu-22.04", "2.35"), ("ubuntu-24.04", "2.39")):
        leg = tmp_path / "legs" / f"machine-tv-stability-{os_name}"
        leg.mkdir(parents=True)
        (leg / "machine_tv_base.json").write_text(json.dumps(report()), encoding="utf-8")
        (leg / "machine-metadata.json").write_text(
            json.dumps({"matrix_os": os_name, "glibc": glibc}), encoding="utf-8"
        )
    proc = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    evidence_path = tmp_path / "cross-machine-evidence.json"
    assert evidence_path.is_file()
    evidence = json.loads(evidence_path.read_text(encoding="utf-8"))
    assert evidence["cases_compared"] == 1
    assert evidence["cross_machine_disagreements"] == []
    assert set(evidence["legs"]) == {
        "machine-tv-stability-ubuntu-22.04",
        "machine-tv-stability-ubuntu-24.04",
    }
    assert evidence["legs"]["machine-tv-stability-ubuntu-22.04"]["glibc"] == "2.35"
    assert evidence["legs"]["machine-tv-stability-ubuntu-24.04"]["glibc"] == "2.39"


def test_cross_machine_compare_fails_on_outcome_disagreement(tmp_path):
    leg22 = tmp_path / "legs" / "machine-tv-stability-ubuntu-22.04"
    leg24 = tmp_path / "legs" / "machine-tv-stability-ubuntu-24.04"
    leg22.mkdir(parents=True)
    leg24.mkdir(parents=True)
    (leg22 / "machine_tv_base.json").write_text(json.dumps(report(False)), encoding="utf-8")
    (leg24 / "machine_tv_base.json").write_text(json.dumps(report(True)), encoding="utf-8")
    proc = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "disagreement" in proc.stderr
    evidence = json.loads((tmp_path / "cross-machine-evidence.json").read_text(encoding="utf-8"))
    assert len(evidence["cross_machine_disagreements"]) == 1
    assert "SOL01-D01" in evidence["cross_machine_disagreements"][0]


def test_cross_machine_compare_reports_single_flat_artifact_as_found_1(tmp_path):
    legs = tmp_path / "legs"
    legs.mkdir()
    (legs / "machine_tv_base.json").write_text(json.dumps(report()), encoding="utf-8")
    (legs / "machine-metadata.json").write_text(
        json.dumps({"matrix_os": "ubuntu-24.04", "glibc": "2.39"}), encoding="utf-8"
    )
    proc = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "found 1 (ubuntu-24.04)" in proc.stderr
    assert not (tmp_path / "cross-machine-evidence.json").exists()


def test_cross_machine_compare_handles_missing_legs_dir_cleanly(tmp_path):
    proc = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "found 0" in proc.stderr
    assert "Traceback" not in proc.stderr


def test_cross_machine_compare_rejects_empty_cases_and_missing_base_file(tmp_path):
    leg22 = tmp_path / "legs" / "machine-tv-stability-ubuntu-22.04"
    leg24 = tmp_path / "legs" / "machine-tv-stability-ubuntu-24.04"
    leg22.mkdir(parents=True)
    leg24.mkdir(parents=True)
    (leg22 / "machine_tv_base.json").write_text(json.dumps({"cases": []}), encoding="utf-8")
    (leg24 / "machine_tv_base.json").write_text(json.dumps(report()), encoding="utf-8")
    proc = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "contains no cases" in proc.stderr

    (leg22 / "machine_tv_base.json").unlink()
    proc2 = subprocess.run(
        ["bash", "-e", "-c", _extract_cross_machine_compare_script()],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 1
    assert "machine_tv_base.json missing from artifact" in proc2.stderr
