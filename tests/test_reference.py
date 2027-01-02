from __future__ import annotations

import argparse
import os
import shutil
import subprocess

import pytest

from scripts.gen_reference import main as generate_main
from scripts.reference import (
    CLI_SCRIPTS,
    ENVIRONMENT_VARIABLES,
    INTERNAL_ENV_ALLOWLIST,
    REPO_ROOT,
    TEST_STUB_ENVIRONMENT_VARIABLES,
    _option_action_count,
    argparse_scripts,
    capture_parsers,
    environment_reads,
    make_targets,
    python_source_texts,
    render_reference,
)


def test_committed_reference_matches_render() -> None:
    assert (REPO_ROOT / "docs/REFERENCE.md").read_text(encoding="utf-8") == render_reference()


def test_render_is_independent_of_environment_defaults(monkeypatch) -> None:
    monkeypatch.setenv("MUMEI_BIN", "/tmp/x/mumei")
    monkeypatch.setenv("MUMEI_REPO", "/tmp/y")
    committed = (REPO_ROOT / "docs/REFERENCE.md").read_text(encoding="utf-8")
    assert render_reference() == committed


def test_generate_report_format_choices_are_rendered() -> None:
    assert "| `--format` | `{table, json, markdown}` |" in render_reference()


def test_check_rejects_tampered_copy(tmp_path, capsys) -> None:
    copy = tmp_path / "REFERENCE.md"
    copy.write_text("tampered", encoding="utf-8")
    assert generate_main(["--check"], reference_path=copy) == 1
    assert "out of date" in capsys.readouterr().err
    assert copy.read_text(encoding="utf-8") == "tampered"


def test_every_make_target_has_a_description() -> None:
    targets = make_targets()
    undocumented = [name for name, description in targets if not description]
    assert undocumented == []


def test_make_help_lists_every_described_target() -> None:
    make = shutil.which("make")
    if make is None:
        pytest.skip("make is not installed")
    result = subprocess.run(
        [make, "help"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    output = result.stdout
    for name, description in make_targets():
        if description:
            assert name in output


def test_uniform_optional_targets_are_data_driven_and_phony() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    assert "DUAL_REPO_SCENARIOS := $(filter-out" in makefile
    assert "DUAL_REPO_SCENARIO_TARGETS := $(foreach scenario" in makefile
    assert ".PHONY: $(DUAL_REPO_SCENARIO_TARGETS)" in makefile
    assert "$(DUAL_REPO_SCENARIO_TARGETS): demo-%:" in makefile
    assert "demo-verify-recheck: ##" not in makefile
    assert (
        "demo-verify-recheck",
        "Run the verify_recheck scenario (real mumei + mumei-agent).",
    ) in make_targets()


def test_filtered_out_generated_target_is_not_phony_only() -> None:
    make = shutil.which("make")
    if make is None:
        pytest.skip("make is not installed")
    env = os.environ.copy()
    env["LC_ALL"] = "C"
    result = subprocess.run(
        [make, "-n", "OPTIONAL_SCENARIOS=verify_attempt", "demo-verify-recheck"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
        env=env,
    )
    assert result.returncode != 0
    assert "No rule to make target 'demo-verify-recheck'" in result.stderr


def test_generated_optional_target_preserves_dual_repo_command() -> None:
    make = shutil.which("make")
    if make is None:
        pytest.skip("make is not installed")
    env = os.environ.copy()
    env.pop("MUMEI_REPO", None)
    env.pop("MUMEI_AGENT_REPO", None)
    result = subprocess.run(
        [make, "-n", "demo-verify-recheck"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
        env=env,
    )
    normalized = " ".join(result.stdout.replace("\\", " ").split())
    assert normalized == (
        "./scripts/run_scenario.sh verify_recheck "
        '--mumei-repo "../mumei" --mumei-agent-repo "../mumei-agent"'
    )


def test_make_without_target_uses_demo_as_default() -> None:
    make = shutil.which("make")
    if make is None:
        pytest.skip("make is not installed")
    default = subprocess.run(
        [make, "-n", "SHELL=/bin/echo"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    explicit = subprocess.run(
        [make, "-n", "SHELL=/bin/echo", "demo"],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert default.stdout == explicit.stdout
    assert "ownership_transfer" in default.stdout


def test_every_argparse_script_is_referenced() -> None:
    assert argparse_scripts() == {script_path for script_path, _ in CLI_SCRIPTS}


def test_lane_d_cli_reference_lists_reproduction_arguments() -> None:
    section = render_reference().split("### `scripts/run_lane_d_field_bench.py`", 1)[1].split("###", 1)[0]
    assert all(
        flag in section
        for flag in (
            "--mumei-bin",
            "--mumei-agent-bin",
            "--output",
            "--enable-llm-arm",
            "--llm-generate",
            "--anchor-signature",
            "--intent-origin",
            "--mumei-repo",
            "--auto-mm-dir",
            "--llm-model",
            "--llm-base-url",
            "--llm-temperature",
            "--llm-timeout",
            "--preflight-dir",
        )
    )


def test_environment_reads_are_documented_or_internal() -> None:
    registered = {name for name, _, _ in ENVIRONMENT_VARIABLES}
    _assert_environment_coverage(
        environment_reads(),
        registered,
        set(INTERNAL_ENV_ALLOWLIST),
    )
    assert set(TEST_STUB_ENVIRONMENT_VARIABLES) <= set(INTERNAL_ENV_ALLOWLIST)
    assert all(INTERNAL_ENV_ALLOWLIST[name] for name in TEST_STUB_ENVIRONMENT_VARIABLES)
    assert not any(
        name in render_reference()
        for name in TEST_STUB_ENVIRONMENT_VARIABLES
    )
    assert all(
        "specimens" not in path.relative_to(REPO_ROOT).parts
        for path, _ in python_source_texts()
    )


def _assert_environment_coverage(
    reads: set[str],
    registered: set[str],
    internal: set[str],
) -> None:
    classified = registered | internal
    assert reads <= classified, f"Unclassified environment reads: {sorted(reads - classified)}"
    assert classified <= reads, f"Stale environment declarations: {sorted(classified - reads)}"


def test_environment_coverage_rejects_stale_allowlist_entries() -> None:
    with pytest.raises(AssertionError, match="Stale environment declarations"):
        _assert_environment_coverage(
            {"CI_FIXTURE_MODE"},
            {"CI_FIXTURE_MODE"},
            {"FAKE_INTERNAL"},
        )


def test_option_count_counts_actions_not_aliases() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-q", "--quiet", action="store_true")
    assert _option_action_count(parser) == 1


def test_parser_option_strings_match_golden_lists() -> None:
    expected = {
        "scripts/unified_reviewer_ux.py": [
            "--artifact", "--expected-sha256", "--require", "--format", "--json-out", "--markdown-out",
        ],
        "scripts/generate_report.py": [
            "--format",
            "--summary",
            "--highlights",
            "--reports-dir",
            "--output",
            "--highlights-output",
            "--report-output",
            "--scenarios",
            "--require-all",
        ],
        "scripts/run_specimen_audits.py": [
            "--mumei-agent-repo",
            "--mumei-repo",
            "--mumei-bin",
            "--timeout",
            "--summary",
            "--scoreboard-dir",
            "--specimens-readme",
            "--top-readme",
            "--with-llm",
            "--llm-provenance",
            "--llm-provenance-schema-version",
            "--render-only",
            "--rescore",
        ],
        "scripts/extract_adjudication_worksheet.py": [
            "--specimens-root",
            "--output",
            "--llm",
            "--include-audit-links",
        ],
        "scripts/run_baselines.py": [
            "--tools",
            "--semgrep-bin",
            "--bandit-bin",
            "--gosec-bin",
            "--slither-bin",
            "--clippy-bin",
            "--solc-bin",
            "--semgrep-rules",
            "--timeout",
            "--summary",
            "--scoreboard-dir",
        "--specimens-readme",
            "--rescore",
        ],
        "scripts/run_llm_only.py": [
            "--model",
            "--runs",
            "--jobs",
            "--only",
            "--timeout",
            "--summary",
            "--scoreboard-dir",
            "--rescore",
        ],
        "scripts/compare_arms.py": ["--model", "--check"],
        "scripts/lane_c_round.py": [
            "--round-dir",
            "--summarize",
            "--worktree",
            "--mumei-agent-repo",
            "--mumei-repo",
            "--mumei-bin",
            "--max-attempts",
            "--jobs",
            "--timeout",
            "--invocation-timeout",
            "--llm-temperature",
            "--llm-provenance",
            "--no-llm-provenance",
            "--llm-provenance-schema-version",
            "--round-label",
            "--prior-round",
            "--baseline-rev",
            "--round1-rev",
            "--round1-agent-prefix",
        ],
        "scripts/capture_openrouter_preflight.py": ["--output-dir", "--base-url", "--model", "--timeout"],
        "scripts/run_prompt_round3.py": ["--output-dir", "--mumei-bin", "--jobs", "--timeout"],
        "scripts/report_prompt_round3.py": ["--evidence-dir", "--output-dir", "--mumei-bin", "--skip-mutation"],
        "scripts/run_contract_bench.py": ["--arm", "--only", "--runs", "--contract-prompt-round", "--strict-temperature", "--jobs", "--timeout", "--mumei-bin", "--lean-bridge", "--check", "--render-only", "--fidelity-rescore", "--reverify"],
        "scripts/run_reference_flow.py": [],
        "scripts/run_field_effectiveness_rust.py": ["--mumei-bin", "--output"],
        "scripts/run_lane_d_field_bench.py": [
            "--mumei-bin",
            "--mumei-agent-bin",
            "--output",
            "--enable-llm-arm",
            "--llm-generate",
            "--anchor-signature",
            "--intent-origin",
            "--mumei-repo",
            "--auto-mm-dir",
            "--llm-model",
            "--llm-base-url",
            "--llm-temperature",
            "--llm-timeout",
            "--preflight-dir",
        ],
        "scripts/recheck_lane_d_domain_restricted.py": [
            "--evidence-dir",
            "--mumei-bin",
            "--output-dir",
        ],
        "scripts/contract_bench_preregistration.py": [],
        "scripts/recheck_lean_dual_checks.py": ["--timeout", "--results"],
        "scripts/run_machine_tv_bench.py": [
            "--mumei-bin",
            "--output",
            "--only",
            "--jobs",
            "--timeout",
            "--retain-bundles",
        ],
        "scripts/compare_machine_tv_runs.py": ["--output"],
        "scripts/check_machine_tv_stability.py": ["--mumei-bin", "--output-dir", "--jobs", "--timeout"],
        "scripts/check_execution_chain.py": ["--expect-head", "--input", "--json"],
        "scripts/run_chain_evidence.py": [
            "--mumei-bin",
            "--mumei-agent-repo",
            "--mumei-agent-python",
            "--source",
            "--output",
        ],
        "scripts/run_link_closure_fixtures.py": ["--mumei-bin"],
        "scripts/verify_chain_evidence.py": ["--mumei-bin", "--json", "--tsa-ca-bundle", "--sigsum-policy", "--online"],
        "scripts/build_trust_report.py": ["--online", "--mumei-bin", "--tsa-ca-bundle", "--sigsum-policy", "--accept-producer-declared", "--json"],
        "scripts/build_migration_trust_report.py": ["--root", "--lane", "--accept-producer-declared", "--output", "--json"],
        "scripts/check_ymd2ord_golden_path.py": ["--output"],
        "scripts/check_ymd2ord_differential.py": [],
        "scripts/package_ymd2ord_public_evidence.py": ["--output"],
        "scripts/generate_reqlinked_validation.py": ["--check"],
        "scripts/generate_refinement_candidates.py": ["--check"],
        "scripts/check_easter3_golden_path.py": ["--output"],
        "scripts/check_payment_ledger_golden_path.py": ["--output"],
        "scripts/evidence_completeness_matrix.py": [
            "--json-out", "--markdown-out", "--dual-checker-report", "--chain-coverage", "--native-bundle", "--source",
            "--expected-build-id", "--llvm-evidence", "--machine-evidence", "--acceptance-evidence",
        ],
        "scripts/measure_llm_contract_mutation_survival.py": ["--results", "--mumei-bin", "--timeout", "--max-cases", "--max-mutants", "--output"],
        "scripts/measure_replacement_recheck.py": ["--mumei-bin", "--mumei-source-commit", "--out", "--scope"],
        "scripts/validate_iteration2_evaluation_plan.py": ["--report", "--candidate", "--witness-status", "--witness-basis"],
        "scripts/check_test_lane_registration.py": ["--repo-root", "--json"],
        "scripts/build_layout_spec_manifest.py": ["--check"],
        "scripts/verify_ymd2ord_evidence.py": ["--json"],
        "scripts/agent_spec_quality_ymd2ord.py": ["--output"],
        "scripts/publish_execution_chain_head.py": ["--lane"],
        "scripts/check_execution_chain_continuity.py": ["--lane", "--json"],
        "scripts/sigsum_monitor.py": [
            "--log-url",
            "--public-key-hex",
            "--expected-digests",
            "--log-public-key-hex",
            "--start-index",
            "--batch-size",
            "--state-file",
            "--output",
        ],
        "scripts/sigsum_token.py": [],
        "scripts/run_native_replay.py": ["--check", "--mumei-bin", "--jobs", "--timeout"],
        "scripts/run_boundary_replay.py": [
            "--check",
            "--only",
            "--candidate-ensures",
            "--mumei-bin",
            "--timeout",
            "--driver-timeout",
        ],
        "scripts/run_port_divergence.py": ["--model", "--mumei-bin", "--timeout", "--json"],
        "scripts/run_port_prompt_ablation.py": ["--prompts", "--model", "--output-dir", "--cases", "--runs", "--jobs", "--timeout", "--helper-shim-min-max", "--mumei-bin"],
        "scripts/run_mutation_control.py": ["--only", "--jobs", "--timeout", "--mumei-bin", "--check", "--render-only"],
        "scripts/run_regression_gate.py": ["--check"],
        "scripts/record_scenario.py": ["--variant", "--output"],
        "scripts/record_model_evidence.py": ["--repo", "--output"],
        "scripts/check_specimens.py": ["--root", "--run-fixed"],
        "scripts/check_evidence_regressions.py": ["--out-dir"],
        "scripts/check_adversarial_port_corpus.py": ["--corpus", "--report", "--check"],
        "scripts/check_fixed_alarm_regression.py": ["--root", "--history", "--budget", "--json"],
        "scripts/report_output_equivalence_coverage.py": ["--results", "--report", "--check"],
        "scripts/review_charter_baseline.py": ["--base", "--out-dir"],
        "scripts/build_ci_evidence_pack.py": ["--scenario-dir", "--output-dir", "--mumei-agent-repo", "--mumei-agent-python", "--mumei-bin"],
        "scripts/verify_ci_evidence_pack.py": ["--mumei-bin", "--reference-contract"],
        "scripts/build_candidate_registry.py": ["--evidence-root", "--output"],
        "scripts/generate_machine_tv_instruction_stream_pilot.py": ["--source", "--mumei-bin", "--llc", "--output"],
        "scripts/check_verify_distribution_reference.py": ["--mumei-bin", "--mumei-agent-python", "--mumei-agent-repo", "--source", "--work-dir"],
        "scripts/update_mumei_agent_pin.py": ["--dry-run", "--check", "--repo-root"],
        "dashboard/cli_report.py": ["--all"],
        "scripts/generate_payment_readiness_report.py": ["--check"],
        "scripts/generate_decision_packets.py": ["--check", "--validate"],
        "scripts/integrate_decision_packet_edges.py": ["--check"],
        "scripts/measure_defect_directed_mutation.py": ["--results", "--mumei-bin", "--timeout", "--max-mutants", "--output"],
        "scripts/measure_negative_domain_mutation.py": ["--results", "--mumei-bin", "--timeout", "--max-mutants", "--output"],
        "scripts/extract_guarddrop_audit_input.py": ["--measurement", "--output"],
    "scripts/validate_decision_record.py": ["--record", "--packet", "--open-rows", "--lane"],
    "scripts/release_decision_sheet.py": [],
    "scripts/run_decision_rehearsal.py": ["--lane", "--row", "--record", "--mumei-bin", "--output-dir"],
    "scripts/ingest_human_decision.py": ["--event", "--packet", "--open-rows", "--lane", "--row", "--policy"],
    "scripts/apply_ingested_decision.py": ["--lane", "--row", "--event", "--mumei-bin", "--output-dir"],
    "scripts/retrieve_decision_event.py": ["--url", "--output", "--overwrite"],
        "scripts/build_intent_traceability.py": [
            "--lane",
            "--output",
            "--validate",
        ],
"scripts/measure_guarddrop_full_cohort.py": ["--results", "--mumei-bin", "--timeout", "--output"],
    "scripts/audit_guarddrop_survivors.py": ["--audit-input", "--output"],
    "scripts/join_guarddrop_decision.py": ["--measurement", "--audit-input", "--audit", "--results", "--output"],
        "scripts/generate_migration_readiness_report.py": ["--check", "--lane"],
        "scripts/replay_requires_witness.py": ["--mumei-bin", "--plan-digest", "--output"],
        "scripts/reconstruct_replay_sidecar.py": ["--repo", "--round", "--executor", "--report", "--rows", "--timeout"],
        "scripts/assemble_execution_log_chain.py": ["--round", "--out", "--verify-bytes"],
        "scripts/lint_ensures_antecedent_exclusion.py": ["--contract-json", "--artifact", "--out"],
        "scripts/evaluate_antecedent_exclusion_lint.py": ["--repo", "--out"],
        "scripts/evaluate_baseline_witness_retention.py": ["--requires", "--params", "--types", "--defect", "--root"],
        "scripts/validate_iteration2_v2_schemas.py": ["--plan", "--report", "--candidate-manifest"],
        "scripts/validate_iteration2_measurement_manifests.py": ["--plan", "--manifest", "--record", "--bundle-dir"],
        "scripts/validate_iteration2_generation_evidence.py": ["--policy", "--evidence"],
        "scripts/generate_iteration2_candidates.py": ["--benchmark", "--workspace", "--mock", "--actor", "--timestamp", "--overwrite", "--openrouter-model", "--openrouter-base-url", "--guidance-variant", "--corpus-rows"],
        "scripts/measure_iteration2.py": ["--plan", "--candidate-manifest", "--candidate-dir", "--iteration1-artifact", "--ports-root", "--witness-root", "--mumei-bin", "--output-dir", "--synthetic", "--actor", "--timestamp"],
        "scripts/measure_iteration2_copy_tiers.py": ["--output"],
        "scripts/measure_iteration2_semantic_copy.py": ["--output"],
        "scripts/author_iteration2_round6_corpus_extension.py": ["--output", "--report"],
        "scripts/author_iteration2_round6_derived_rows.py": ["--output"],
        "scripts/author_iteration2_round7_derived_rows.py": ["--output"],
        "scripts/author_iteration2_round7_corpus_extension.py": ["--output", "--report"],
        "scripts/generate_migration_review_queue.py": ["--execution", "--output-json", "--output-md"],
        "scripts/package_iteration2_sidecar.py": ["--mumei-bin", "--z3-lib-dir", "--plan", "--proofs-root", "--bundle-tarball", "--producer-revision", "--vacuity-dir", "--refusals", "--output-dir"],
        "scripts/run_golden_path_live_llm.py": ["--scenario-dir", "--atom", "--mumei-bin", "--output-dir", "--with-llm", "--model", "--include-full-text"],
        "scripts/package_iteration2_bundle.py": ["--plan", "--executor-output", "--candidate-dir", "--iteration1-artifact", "--candidate-manifest", "--output-dir", "--producer-merge-commit", "--synthetic", "--generation-workspace", "--generation-evidence", "--producer-note"],
        "scripts/generate_iteration2_freeze_plan.py": ["--iteration1-report", "--artifact-reference", "--candidate-manifest", "--candidate-manifest-document", "--generation-freeze-handoff", "--executor-identity", "--lane", "--output"],
        "scripts/t7c2_blinded_packets.py": [],
        "scripts/human_intake.py": [],
        "scripts/human_intake_wizard.py": [],
        "scripts/human_intake_channel.py": [],
        "scripts/human_intake_github_adapter.py": [],
        "scripts/human_intake_completion.py": [],
        "scripts/verify_scored_sheet_provenance.py": [],
        "scripts/validate_scored_sheet_evaluation_plan.py": ["--plan-sha256"],
        "scripts/track_a_adjudication.py": [],
        "scripts/package_blinded_reviewer_distribution.py": [],
        "scripts/run_starlette_positive_control.py": [
            "--repo-root",
            "--starlette-repo",
            "--mumei-agent-checkout",
            "--mumei-bin",
            "--python-executable",
            "--preregistration-merge-commit",
        ],
        "scripts/validate_starlette_positive_control_evidence.py": ["--report"],
        "scripts/run_werkzeug_positive_control.py": [
            "--repo-root",
            "--werkzeug-repo",
            "--mumei-agent-checkout",
            "--mumei-bin",
            "--base-python",
            "--uv-bin",
        ],
        "scripts/validate_werkzeug_positive_control_evidence.py": ["--repo-root"],
        "scripts/build_starlette_positive_control_report.py": ["--repo-root", "--output"],
        "scripts/build_starlette_positive_control_adjudication_packet.py": ["--evidence-root", "--output-dir"],
        "scripts/build_werkzeug_positive_control_adjudication_packet.py": ["--evidence-root", "--output-dir"],
        "scripts/validate_starlette_positive_control_adjudication.py": ["--evidence-root"],
        "scripts/validate_werkzeug_positive_control_adjudication.py": ["--evidence-root", "--out"],
        "scripts/build_starlette_positive_control_closeout_report.py": [
            "--evidence-root",
            "--packet-dir",
            "--adjudication",
            "--sheet-provenance",
            "--output",
            "--evaluation-plan",
            "--plan-sha256",
            "--verify-report-sha256",
            "--check",
        ],
        "scripts/build_werkzeug_positive_control_closeout_report.py": [
            "--evidence-root",
            "--packet-dir",
            "--adjudication",
            "--sheet-provenance",
            "--output",
            "--evaluation-plan",
            "--plan-sha256",
            "--verify-report-sha256",
            "--check",
        ],
        "scripts/run_semantic_gap_controls.py": ["--controls", "--output", "--design-doc"],
        "scripts/check_ymd2ord_r7_formalization_candidate.py": ["--root", "--mumei-bin"],
        "scripts/check_ymd2ord_r10_formalization_candidate.py": ["--root", "--mumei-bin"],
        "scripts/check_ymd2ord_r10_formalization_application.py": ["--root", "--mumei-bin"],
        "scripts/run_three_layer_spec_sqrt.py": ["--fixture", "--output", "--rubric", "--semantic-controls"],
        "scripts/run_io_behavioral_refinement.py": ["--spec", "--output", "--negative-controls"],
        "scripts/run_runtime_scheduler_mutation.py": ["--mumei-repo", "--output"],
        "scripts/run_world_effect_traces.py": ["--mumei-bin", "--output-dir", "--kill-worker"],
        "scripts/run_verified_kernel_benchmarks.py": [
            "--fixture", "--live", "--check", "--output", "--sha256", "--mumei-bin", "--llc-bin", "--cc-bin",
        ],
        "scripts/run_external_verifier_controls.py": [
            "--mumei-agent-repo", "--mumei-agent-python", "--mumei-bin",
            "--ethos-bin", "--cpc-signature-root", "--json",
        ],
    }
    for script_path, parser in capture_parsers():
        option_strings = [
            option
            for action in parser._actions
            if action.dest != "help"
            for option in action.option_strings
        ]
        assert option_strings == expected[script_path]
