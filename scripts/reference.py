from __future__ import annotations

import argparse
import ast
import importlib
import os
import re
import sys
from contextlib import contextmanager
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = REPO_ROOT / "scripts"
DASHBOARD_DIR = REPO_ROOT / "dashboard"
CLI_SCRIPTS = (
    ("scripts/unified_reviewer_ux.py", "unified_reviewer_ux"),
    ("scripts/generate_report.py", "generate_report"),
    ("scripts/run_specimen_audits.py", "run_specimen_audits"),
    ("scripts/extract_adjudication_worksheet.py", "extract_adjudication_worksheet"),
    ("scripts/run_baselines.py", "run_baselines"),
    ("scripts/run_llm_only.py", "run_llm_only"),
    ("scripts/compare_arms.py", "compare_arms"),
    ("scripts/lane_c_round.py", "lane_c_round"),
    ("scripts/capture_openrouter_preflight.py", "capture_openrouter_preflight"),
    ("scripts/run_prompt_round3.py", "run_prompt_round3"),
    ("scripts/report_prompt_round3.py", "report_prompt_round3"),
    ("scripts/run_contract_bench.py", "run_contract_bench"),
    ("scripts/run_lane_d_field_bench.py", "run_lane_d_field_bench"),
    ("scripts/run_reference_flow.py", "run_reference_flow"),
    ("scripts/run_field_effectiveness_rust.py", "run_field_effectiveness_rust"),
    ("scripts/recheck_lane_d_domain_restricted.py", "recheck_lane_d_domain_restricted"),
    ("scripts/contract_bench_preregistration.py", "contract_bench_preregistration"),
    ("scripts/recheck_lean_dual_checks.py", "recheck_lean_dual_checks"),
    ("scripts/run_machine_tv_bench.py", "run_machine_tv_bench"),
    ("scripts/compare_machine_tv_runs.py", "compare_machine_tv_runs"),
    ("scripts/check_machine_tv_stability.py", "check_machine_tv_stability"),
    ("scripts/check_execution_chain.py", "check_execution_chain"),
    ("scripts/run_chain_evidence.py", "run_chain_evidence"),
    ("scripts/run_link_closure_fixtures.py", "run_link_closure_fixtures"),
    ("scripts/verify_chain_evidence.py", "verify_chain_evidence"),
    ("scripts/build_trust_report.py", "build_trust_report"),
    ("scripts/build_migration_trust_report.py", "build_migration_trust_report"),
    ("scripts/check_ymd2ord_golden_path.py", "check_ymd2ord_golden_path"),
    ("scripts/check_ymd2ord_differential.py", "check_ymd2ord_differential"),
    ("scripts/check_ymd2ord_r7_formalization_candidate.py", "check_ymd2ord_r7_formalization_candidate"),
    ("scripts/check_ymd2ord_r10_formalization_candidate.py", "check_ymd2ord_r10_formalization_candidate"),
    ("scripts/check_ymd2ord_r10_formalization_application.py", "check_ymd2ord_r10_formalization_application"),
    ("scripts/package_ymd2ord_public_evidence.py", "package_ymd2ord_public_evidence"),
    ("scripts/check_easter3_golden_path.py", "check_easter3_golden_path"),
    ("scripts/check_payment_ledger_golden_path.py", "check_payment_ledger_golden_path"),
    ("scripts/evidence_completeness_matrix.py", "evidence_completeness_matrix"),
    ("scripts/generate_reqlinked_validation.py", "generate_reqlinked_validation"),
    ("scripts/generate_refinement_candidates.py", "generate_refinement_candidates"),
    ("scripts/generate_payment_readiness_report.py", "generate_payment_readiness_report"),
    ("scripts/measure_defect_directed_mutation.py", "measure_defect_directed_mutation"),
    ("scripts/measure_negative_domain_mutation.py", "measure_negative_domain_mutation"),
    ("scripts/extract_guarddrop_audit_input.py", "extract_guarddrop_audit_input"),
    ("scripts/validate_decision_record.py", "validate_decision_record"),
    ("scripts/release_decision_sheet.py", "release_decision_sheet"),
    ("scripts/run_decision_rehearsal.py", "run_decision_rehearsal"),
    ("scripts/ingest_human_decision.py", "ingest_human_decision"),
    ("scripts/human_intake.py", "human_intake"),
    ("scripts/human_intake_wizard.py", "human_intake_wizard"),
    ("scripts/human_intake_channel.py", "human_intake_channel"),
    ("scripts/human_intake_github_adapter.py", "human_intake_github_adapter"),
    ("scripts/human_intake_completion.py", "human_intake_completion"),
    ("scripts/verify_scored_sheet_provenance.py", "verify_scored_sheet_provenance"),
    ("scripts/validate_scored_sheet_evaluation_plan.py", "validate_scored_sheet_evaluation_plan"),
    ("scripts/apply_ingested_decision.py", "apply_ingested_decision"),
    ("scripts/retrieve_decision_event.py", "retrieve_decision_event"),
    ("scripts/build_intent_traceability.py", "build_intent_traceability"),
    ("scripts/measure_guarddrop_full_cohort.py", "measure_guarddrop_full_cohort"),
    ("scripts/audit_guarddrop_survivors.py", "audit_guarddrop_survivors"),
    ("scripts/join_guarddrop_decision.py", "join_guarddrop_decision"),
    ("scripts/measure_llm_contract_mutation_survival.py", "measure_llm_contract_mutation_survival"),
    ("scripts/measure_replacement_recheck.py", "measure_replacement_recheck"),
    ("scripts/validate_iteration2_evaluation_plan.py", "validate_iteration2_evaluation_plan"),
    ("scripts/validate_iteration2_v2_schemas.py", "validate_iteration2_v2_schemas"),
    ("scripts/validate_iteration2_measurement_manifests.py", "validate_iteration2_measurement_manifests"),
    ("scripts/validate_iteration2_generation_evidence.py", "validate_iteration2_generation_evidence"),
    ("scripts/generate_iteration2_candidates.py", "generate_iteration2_candidates"),
    ("scripts/build_candidate_registry.py", "build_candidate_registry"),
    ("scripts/generate_machine_tv_instruction_stream_pilot.py", "generate_machine_tv_instruction_stream_pilot"),
    ("scripts/measure_iteration2.py", "measure_iteration2"),
    ("scripts/measure_iteration2_copy_tiers.py", "measure_iteration2_copy_tiers"),
    ("scripts/measure_iteration2_semantic_copy.py", "measure_iteration2_semantic_copy"),
    ("scripts/author_iteration2_round6_corpus_extension.py", "author_iteration2_round6_corpus_extension"),
    ("scripts/author_iteration2_round6_derived_rows.py", "author_iteration2_round6_derived_rows"),
    ("scripts/author_iteration2_round7_corpus_extension.py", "author_iteration2_round7_corpus_extension"),
    ("scripts/author_iteration2_round7_derived_rows.py", "author_iteration2_round7_derived_rows"),
    ("scripts/package_iteration2_bundle.py", "package_iteration2_bundle"),
    ("scripts/package_iteration2_sidecar.py", "package_iteration2_sidecar"),
    ("scripts/generate_migration_review_queue.py", "generate_migration_review_queue"),
    ("scripts/run_golden_path_live_llm.py", "run_golden_path_live_llm"),
    ("scripts/generate_iteration2_freeze_plan.py", "generate_iteration2_freeze_plan"),
    ("scripts/replay_requires_witness.py", "replay_requires_witness"),
    ("scripts/reconstruct_replay_sidecar.py", "reconstruct_replay_sidecar"),
    ("scripts/assemble_execution_log_chain.py", "assemble_execution_log_chain"),
    ("scripts/lint_ensures_antecedent_exclusion.py", "lint_ensures_antecedent_exclusion"),
    ("scripts/evaluate_antecedent_exclusion_lint.py", "evaluate_antecedent_exclusion_lint"),
    ("scripts/evaluate_baseline_witness_retention.py", "evaluate_baseline_witness_retention"),
    ("scripts/check_test_lane_registration.py", "check_test_lane_registration"),
    ("scripts/build_layout_spec_manifest.py", "build_layout_spec_manifest"),
    ("scripts/generate_decision_packets.py", "generate_decision_packets"),
    ("scripts/generate_migration_readiness_report.py", "generate_migration_readiness_report"),
    ("scripts/integrate_decision_packet_edges.py", "integrate_decision_packet_edges"),
    ("scripts/verify_ymd2ord_evidence.py", "verify_ymd2ord_evidence"),
    ("scripts/agent_spec_quality_ymd2ord.py", "agent_spec_quality_ymd2ord"),
    ("scripts/run_native_replay.py", "run_native_replay"),
    ("scripts/run_boundary_replay.py", "run_boundary_replay"),
    ("scripts/run_port_divergence.py", "run_port_divergence"),
    ("scripts/run_port_prompt_ablation.py", "run_port_prompt_ablation"),
    ("scripts/run_mutation_control.py", "run_mutation_control"),
    ("scripts/run_regression_gate.py", "run_regression_gate"),
    ("scripts/record_scenario.py", "record_scenario"),
    ("scripts/record_model_evidence.py", "record_model_evidence"),
    ("scripts/check_specimens.py", "check_specimens"),
    ("scripts/check_evidence_regressions.py", "check_evidence_regressions"),
    ("scripts/check_adversarial_port_corpus.py", "check_adversarial_port_corpus"),
    ("scripts/check_fixed_alarm_regression.py", "check_fixed_alarm_regression"),
    ("scripts/report_output_equivalence_coverage.py", "report_output_equivalence_coverage"),
    ("scripts/review_charter_baseline.py", "review_charter_baseline"),
    ("scripts/build_ci_evidence_pack.py", "build_ci_evidence_pack"),
    ("scripts/verify_ci_evidence_pack.py", "verify_ci_evidence_pack"),
    ("scripts/check_verify_distribution_reference.py", "check_verify_distribution_reference"),
    ("scripts/update_mumei_agent_pin.py", "update_mumei_agent_pin"),
    ("scripts/publish_execution_chain_head.py", "publish_execution_chain_head"),
    ("scripts/check_execution_chain_continuity.py", "check_execution_chain_continuity"),
    ("scripts/sigsum_monitor.py", "sigsum_monitor"),
    ("scripts/sigsum_token.py", "sigsum_token"),
    ("scripts/t7c2_blinded_packets.py", "t7c2_blinded_packets"),
    ("scripts/track_a_adjudication.py", "track_a_adjudication"),
    ("scripts/package_blinded_reviewer_distribution.py", "package_blinded_reviewer_distribution"),
    ("scripts/run_starlette_positive_control.py", "run_starlette_positive_control"),
    ("scripts/run_werkzeug_positive_control.py", "run_werkzeug_positive_control"),
    ("scripts/validate_werkzeug_positive_control_evidence.py", "validate_werkzeug_positive_control_evidence"),
    ("scripts/validate_starlette_positive_control_evidence.py", "validate_starlette_positive_control_evidence"),
    ("scripts/build_starlette_positive_control_report.py", "build_starlette_positive_control_report"),
    ("scripts/build_starlette_positive_control_adjudication_packet.py", "build_starlette_positive_control_adjudication_packet"),
    ("scripts/build_werkzeug_positive_control_adjudication_packet.py", "build_werkzeug_positive_control_adjudication_packet"),
    ("scripts/validate_starlette_positive_control_adjudication.py", "validate_starlette_positive_control_adjudication"),
    ("scripts/validate_werkzeug_positive_control_adjudication.py", "validate_werkzeug_positive_control_adjudication"),
    ("scripts/build_starlette_positive_control_closeout_report.py", "build_starlette_positive_control_closeout_report"),
    ("scripts/build_werkzeug_positive_control_closeout_report.py", "build_werkzeug_positive_control_closeout_report"),
    ("scripts/run_semantic_gap_controls.py", "run_semantic_gap_controls"),
    ("scripts/run_three_layer_spec_sqrt.py", "run_three_layer_spec_sqrt"),
    ("scripts/run_io_behavioral_refinement.py", "run_io_behavioral_refinement"),
    ("scripts/run_runtime_scheduler_mutation.py", "run_runtime_scheduler_mutation"),
    ("scripts/run_world_effect_traces.py", "run_world_effect_traces"),
    ("scripts/run_verified_kernel_benchmarks.py", "run_verified_kernel_benchmarks"),
    ("scripts/run_external_verifier_controls.py", "run_external_verifier_controls"),
    ("dashboard/cli_report.py", "cli_report"),
)
ENVIRONMENT_VARIABLES = (
    (
        "CI_FIXTURE_MODE",
        "Make default: `1`; direct runner: unset",
        "Enables recorded fixtures when exactly `1`; `make demo-ci` always selects fixture mode.",
    ),
    (
        "MUMEI_REPO",
        "`../mumei` sibling checkout",
        "Read from repos.env, then the process environment; otherwise resolves the sibling checkout.",
    ),
    (
        "MUMEI_AGENT_REPO",
        "`../mumei-agent` sibling checkout",
        "Read from repos.env, then the process environment; otherwise resolves the sibling checkout.",
    ),
    (
        "MUMEI_LEAN_REPO",
        "`../mumei-lean` sibling checkout",
        "Read from repos.env, then the process environment; otherwise resolves the sibling checkout.",
    ),
    (
        "MUMEI_BIN",
        "release binary, otherwise debug binary under MUMEI_REPO",
        "Read from repos.env, then the process environment; direct audit options can override it.",
    ),
    (
        "REQLINKED_REPRODUCE",
        "opt-in flag enabling the slow solver re-execution reproduction test",
        "Set to 1 in the integration workflow so committed requirement-linked validation artifacts are re-derived byte-exactly in CI.",
    ),
    (
        "MUMEI_DEMO_REQUIRE_EXTERNAL_VERIFIER",
        "unset; the external verifier controls are skipped when their tools are missing",
        "Set to 1 in the integration workflow so a missing Mumei binary or agent gate fails instead of skipping.",
    ),
    (
        "MUMEI_AGENT_PYTHON",
        "agent .venv/bin/python, otherwise python on PATH or the current interpreter",
        "Read from repos.env, then the process environment, before choosing an available Python.",
    ),
    (
        "LLM_BASE_URL",
        "`https://api.openai.com/v1`",
        "OpenAI-compatible endpoint for `scripts/run_llm_only.py` and the LLM arms of "
        "`scripts/run_contract_bench.py` (same name as mumei-agent).",
    ),
    (
        "LLM_MODEL",
        "`gpt-4o`",
        "Model reviewed by `scripts/run_llm_only.py`; names the `llm_only/<model>.json` records "
        "that `scripts/compare_arms.py` reads.",
    ),
    (
        "LLM_TEMPERATURE",
        "unset",
        "Recorded by `scripts/lane_c_round.py` as the round's temperature pin (process environment, "
        "then the mumei-agent `.env`); `--llm-temperature` sets it for every audit "
        "(same name as mumei-agent).",
    ),
    (
        "MUMEI_DEMO_TSA_URL",
        "`http://timestamp.digicert.com`",
        "RFC 3161 timestamp authority queried for the chain-evidence strong witness; "
        "acquisition is best-effort and absence degrades the time-authenticity grade only.",
    ),
    (
        "MUMEI_DEMO_SIGSUM_KEY",
        "unset (witness not produced)",
        "Hex-encoded 32-byte Ed25519 seed signing sigsum leaf submissions for the chain-evidence "
        "fork-resistance witness. Sensitive: store only in CI secret storage; never printed.",
    ),
    (
        "MUMEI_DEMO_SIGSUM_LOG_URL",
        "`https://seasalp.glasklar.is`",
        "sigsum transparency log endpoint for chain-evidence witness submission.",
    ),
    (
        "MUMEI_DEMO_SIGSUM_LOG_KEY",
        "unset (witness not produced)",
        "Hex-encoded 32-byte Ed25519 public key of the sigsum log, pinned explicitly by the operator; "
        "never discovered online.",
    ),
    (
        "MUMEI_DEMO_SIGSUM_REGISTRY",
        "unset (per-pack artifact only)",
        "Path of the shared sigsum expected-digest registry file the producer appends every accepted "
        "submission to; the monitor lane consumes the committed copy of this registry.",
    ),
    (
        "MUMEI_DEMO_SIGSUM_TOKEN",
        "unset (no rate-limit token attached)",
        "Optional '<domain> <signature hex>' sigsum submit-token header value for rate limiting, "
        "created offline with `scripts/sigsum_token.py`; a static non-secret string by upstream "
        "design. Live witnessing remains dormant until the operator publishes the DNS record (mumei-demo#468).",
    ),
    (
        "MUMEI_DEMO_SIGSUM_TOKEN_PUBLIC_KEY",
        "unset (required when MUMEI_DEMO_SIGSUM_TOKEN is set)",
        "Hex-encoded 32-byte Ed25519 rate-limit *public* key the submit token is cryptographically "
        "verified against before any network use; non-secret public material. Mandatory when the "
        "token is configured: an unverifiable token is never submitted.",
    ),
    (
        "NL_REQUIREMENTS_FILE",
        "`spec_text.md`",
        "Read from repos.env, then the process environment; selects the natural-language requirements input.",
    ),
)
TEST_STUB_ENVIRONMENT_VARIABLES = (
    "MUMEI_STUB_CHARTER_EXIT",
    "MUMEI_STUB_CHARTER_STDOUT",
    "MUMEI_STUB_CLAIMS_EXIT",
    "MUMEI_STUB_CLAIMS_MARKER",
    "MUMEI_STUB_CLAIMS_MODE",
    "MUMEI_STUB_CLAIMS_STDERR",
    "MUMEI_STUB_CONTROLS_EXIT",
    "MUMEI_STUB_CONTROLS_STDOUT",
    "MUMEI_STUB_FIXTURE_DIR",
    "MUMEI_STUB_OBSERVE_EXIT",
    "MUMEI_STUB_OBSERVE_REPORT",
    "MUMEI_STUB_VERIFY_EXIT",
)
INTERNAL_ENV_ALLOWLIST = {
    **{
        name: "Test-only child-process controls; not user configuration."
        for name in TEST_STUB_ENVIRONMENT_VARIABLES
    },
    "GITHUB_RUN_ATTEMPT": "Read-only GitHub Actions run metadata for the chain witness binding; not user configuration.",
    "GITHUB_RUN_ID": "Read-only GitHub Actions run metadata for the chain witness binding; not user configuration.",
    "GITHUB_REPOSITORY": "Read-only GitHub Actions repository metadata for the chain witness binding; not user configuration.",
    "GITHUB_SERVER_URL": "Read-only GitHub Actions server metadata for the chain witness binding; not user configuration.",
    "GITHUB_SHA": "Read-only GitHub Actions commit metadata for the chain witness binding; not user configuration.",
    "GITHUB_WORKFLOW": "Read-only GitHub Actions workflow metadata for the chain witness binding; not user configuration.",
    "LLM_API_KEY": "Credential for audit metadata and the LLM-only review; the value is never reported.",
    "OPENROUTER_API_KEY": "Credential for the opt-in OpenRouter generation adapter; the value is never reported.",
    "MUMEI_STD_PATH": "Internal child-process override for the Mumei standard-library path.",    "LLVM_SYS_170_PREFIX": "Toolchain locator passed through to the pinned mumei/llvm child processes; not user configuration.",

    "HOME": "Isolated per-invocation by the golden path lane so the mumei proof-store cache never makes re-verification dishonest; not user configuration.",
    "OPENAI_API_KEY": "Credential for audit metadata and the LLM-only review; the value is never reported.",
    "OUT": "Private capture directory passed from the preregistration harness to the offline GitHub CLI fixture.",
    "PATH": "System tool search path inherited by the offline dry run after prepending its GitHub CLI fixture.",
}


@contextmanager
def _neutralized_environment():
    names = {name for name, _, _ in ENVIRONMENT_VARIABLES} | set(INTERNAL_ENV_ALLOWLIST)
    saved = {name: os.environ[name] for name in names if name in os.environ}
    for name in names:
        os.environ.pop(name, None)
    try:
        yield
    finally:
        for name in names:
            os.environ.pop(name, None)
        os.environ.update(saved)


MAKE_VARIABLES = (
    "MUMEI_REPO",
    "MUMEI_AGENT_REPO",
    "SCENARIOS",
    "SCALE_SCENARIOS",
    "OPTIONAL_SCENARIOS",
    "OPTIONAL_CUSTOM_SCENARIOS",
    "NO_MM_AUDIT_LANGUAGES",
)
SCENARIO_LISTS = {
    "SCENARIOS": "Default sequence used by `demo` and `demo-ci`.",
    "SCALE_SCENARIOS": "Large-scale scenarios, separate from the default CI sequence.",
    "OPTIONAL_SCENARIOS": "Optional scenarios kept outside the default sequence.",
}
MAKE_VARIABLE_DESCRIPTIONS = {
    "MUMEI_REPO": "Default sibling Mumei checkout; a Make command-line assignment can override it.",
    "MUMEI_AGENT_REPO": "Default sibling mumei-agent checkout; a Make command-line assignment can override it.",
    "OPTIONAL_CUSTOM_SCENARIOS": "Optional scenarios with custom fixture, repository-argument, or reporting behavior; other optional scenarios use the generated uniform target shape.",
    "NO_MM_AUDIT_LANGUAGES": "Languages included by the no-.mm audit target.",
}
EXCLUDED_SOURCE_PARTS = {
    ".cache",
    ".git",
    ".pytest_cache",
    ".venv",
    "__pycache__",
    "build",
    "dist",
    "node_modules",
    "specimens",
    "target",
    "venv",
}


def _markdown_cell(value: str) -> str:
    return " ".join(value.replace("|", "\\|").split())


def _makefile_text() -> str:
    return (REPO_ROOT / "Makefile").read_text(encoding="utf-8")


def generated_dual_repo_targets() -> list[tuple[str, str]]:
    variables = make_variables()
    optional = variables.get("OPTIONAL_SCENARIOS", "").split()
    custom = set(variables.get("OPTIONAL_CUSTOM_SCENARIOS", "").split())
    return [
        (
            "demo-" + scenario.replace("_", "-"),
            f"Run the {scenario} scenario (real mumei + mumei-agent).",
        )
        for scenario in optional
        if scenario not in custom
    ]


def make_targets() -> list[tuple[str, str | None]]:
    targets = []
    for line in _makefile_text().splitlines():
        match = re.match(r"^([A-Za-z0-9_.-]+)\s*:(.*)$", line)
        if not match or match.group(1).startswith("."):
            continue
        rest = match.group(2)
        if rest.startswith(("=", "?", "+", "!")):
            continue
        description = re.search(r"##\s*(.*)$", rest)
        targets.append(
            (match.group(1), description.group(1).strip() if description else None)
        )
    documented = {name for name, _ in targets}
    targets.extend(
        (name, description)
        for name, description in generated_dual_repo_targets()
        if name not in documented
    )
    return targets


def make_variables() -> dict[str, str]:
    variables = {}
    assignment = re.compile(r"^([A-Z][A-Z0-9_]*)\s*(?::=|\?=)\s*(.*?)\s*$")
    for line in _makefile_text().splitlines():
        match = assignment.match(line)
        if match:
            variables[match.group(1)] = match.group(2)
    return variables


def _visible_actions(parser: argparse.ArgumentParser):
    return [
        action
        for action in parser._actions
        if action.dest != "help" and action.help != argparse.SUPPRESS
    ]


def _option_strings(action: argparse.Action) -> str:
    options = action.option_strings or [action.dest]
    return ", ".join(f"`{_markdown_cell(option)}`" for option in options)


def _value_placeholder(action: argparse.Action) -> str:
    if action.choices is not None:
        choices = action.choices
        if isinstance(choices, (set, frozenset)):
            choices = sorted(choices, key=str)
        label = "{" + ", ".join(str(choice) for choice in choices) + "}"
        return f"`{_markdown_cell(label)}`"
    if action.option_strings and action.nargs == 0:
        return "—"
    name = action.metavar or action.dest.upper()
    if isinstance(name, tuple):
        name = " ".join(str(item) for item in name)
    placeholder = f"<{name}>"
    if action.nargs in {"*", "+"}:
        placeholder += "..."
    elif isinstance(action.nargs, int) and action.nargs > 1:
        placeholder += f" × {action.nargs}"
    return f"`{_markdown_cell(placeholder)}`"


def _required(action: argparse.Action) -> str:
    if action.option_strings:
        return "yes" if action.required else "no"
    return "no" if action.nargs in {"?", "*"} else "yes"


def _format_default(action: argparse.Action) -> str:
    value = action.default
    if value is None or value is argparse.SUPPRESS:
        return "—"
    if isinstance(value, bool):
        return f"`{str(value).lower()}`"
    if isinstance(value, (list, tuple)):
        if action.dest == "scenarios":
            return f"`SCENARIO_ORDER` ({len(value)} names)"
        return f"`{_markdown_cell(', '.join(str(item) for item in value))}`"
    if isinstance(value, Path):
        value = str(value)
    if isinstance(value, str) and Path(value).is_absolute():
        value = os.path.relpath(value, REPO_ROOT)
    return f"`{_markdown_cell(str(value))}`"


def capture_parsers() -> list[tuple[str, argparse.ArgumentParser]]:
    for directory in (REPO_ROOT, SCRIPTS_DIR, DASHBOARD_DIR):
        if str(directory) not in sys.path:
            sys.path.insert(0, str(directory))
    with _neutralized_environment():
        captured = []
        for script_path, module_name in CLI_SCRIPTS:
            module = importlib.import_module(module_name)
            captured.append((script_path, module.build_parser()))
        return captured


def _parser_description(parser: argparse.ArgumentParser) -> str:
    return _markdown_cell(parser.description or "—")


def _option_action_count(parser: argparse.ArgumentParser) -> int:
    return sum(bool(action.option_strings) for action in _visible_actions(parser))


def _render_cli() -> list[str]:
    lines = [
        "| Script | Option count | Description |",
        "|---|---:|---|",
    ]
    parsers = capture_parsers()
    for script_path, parser in parsers:
        option_count = _option_action_count(parser)
        lines.append(
            f"| `{script_path}` | {option_count} | "
            f"{_parser_description(parser)} |"
        )
    for script_path, parser in parsers:
        lines.extend(
            [
                "",
                f"### `{script_path}`",
                "",
                _parser_description(parser),
                "",
                "| Option | Value | Required | Default | Description |",
                "|---|---|---|---|---|",
            ]
        )
        for action in _visible_actions(parser):
            help_text = _markdown_cell(action.help or "—")
            lines.append(
                f"| {_option_strings(action)} | {_value_placeholder(action)} | "
                f"{_required(action)} | {_format_default(action)} | {help_text} |"
            )
    return lines


def _render_make_targets() -> list[str]:
    lines = [
        "| Target | Description |",
        "|---|---|",
    ]
    for target, description in make_targets():
        lines.append(
            f"| `{target}` | {_markdown_cell(description or '—')} |"
        )
    return lines


def _render_make_variables() -> list[str]:
    variables = make_variables()
    lines = [
        "| Variable | Default or values | Description |",
        "|---|---|---|",
    ]
    for name in MAKE_VARIABLES:
        value = variables.get(name, "")
        if name in SCENARIO_LISTS:
            entries = value.split()
            rendered_value = (
                f"{len(entries)} scenarios: "
                + ", ".join(f"`{entry}`" for entry in entries)
            )
            description = SCENARIO_LISTS[name]
        elif name == "NO_MM_AUDIT_LANGUAGES":
            entries = value.split()
            rendered_value = ", ".join(f"`{entry}`" for entry in entries)
            description = MAKE_VARIABLE_DESCRIPTIONS[name]
        else:
            rendered_value = f"`{value}`"
            description = MAKE_VARIABLE_DESCRIPTIONS[name]
        lines.append(
            f"| `{name}` | {rendered_value} | {_markdown_cell(description)} |"
        )
    return lines


def _render_environment() -> list[str]:
    lines = [
        "| Variable | Default or fallback | Description |",
        "|---|---|---|",
    ]
    for name, default, description in ENVIRONMENT_VARIABLES:
        lines.append(
            f"| `{name}` | {_markdown_cell(default)} | "
            f"{_markdown_cell(description)} |"
        )
    return lines


def render_reference() -> str:
    lines = [
        "<!-- Generated by `./scripts/gen_reference.py`; do not edit by hand. -->",
        "",
        "# Repository Reference",
        "",
        "Generated from the Makefile, argparse definitions, and environment registry.",
        "",
        "## Make targets",
        "",
        *_render_make_targets(),
        "",
        "## Make variables",
        "",
        *_render_make_variables(),
        "",
        "Scenario names and counts reflect the Makefile lists; optional and large-scale "
        "scenarios remain outside the default sequence.",
        "",
        "## CLI options",
        "",
        *_render_cli(),
        "",
        "## Environment variables",
        "",
        *_render_environment(),
        "",
    ]
    return "\n".join(lines)


def python_source_texts() -> list[tuple[Path, str]]:
    sources = []
    for path in REPO_ROOT.rglob("*.py"):
        relative = path.relative_to(REPO_ROOT)
        if EXCLUDED_SOURCE_PARTS.intersection(relative.parts):
            continue
        source = path.read_text(encoding="utf-8")
        sources.append((path, source))
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "write_text"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and "os.environ" in node.args[0].value
            ):
                sources.append((path, node.args[0].value))

    runner = SCRIPTS_DIR / "run_scenario.sh"
    shell_text = runner.read_text(encoding="utf-8")
    embedded = re.search(
        r"(?ms)^python3 - .*?<<'PY'\n(.*?)^PY\s*$",
        shell_text,
    )
    if embedded:
        sources.append((runner, embedded.group(1)))
    return sources


def _is_os_environ(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and node.attr == "environ"
        and isinstance(node.value, ast.Name)
        and node.value.id == "os"
    )


def _literal_strings(node: ast.AST) -> set[str]:
    if not isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return set()
    return {
        item.value
        for item in node.elts
        if isinstance(item, ast.Constant) and isinstance(item.value, str)
    }


def environment_reads() -> set[str]:
    names = set()
    for path, source in python_source_texts():
        try:
            tree = ast.parse(source, filename=str(path))
        except SyntaxError:
            continue
        literal_bindings = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = node.value
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                values = _literal_strings(value)
                for target in targets:
                    if isinstance(target, ast.Name) and values:
                        literal_bindings[target.id] = values
            elif isinstance(node, ast.For) and isinstance(node.target, ast.Name):
                values = _literal_strings(node.iter)
                if isinstance(node.iter, ast.Name):
                    values.update(literal_bindings.get(node.iter.id, set()))
                if values:
                    literal_bindings[node.target.id] = values

        for node in ast.walk(tree):
            if isinstance(node, ast.Subscript) and _is_os_environ(node.value):
                index = node.slice
                if isinstance(index, ast.Constant) and isinstance(index.value, str):
                    names.add(index.value)
            if not isinstance(node, ast.Call):
                continue
            function = node.func
            is_environment_get = (
                isinstance(function, ast.Attribute)
                and function.attr in {"get", "getenv"}
                and (
                    _is_os_environ(function.value)
                    or isinstance(function.value, ast.Name)
                    and function.value.id == "os"
                    and function.attr == "getenv"
                )
            ) or isinstance(function, ast.Name) and function.id == "getenv"
            if not is_environment_get or not node.args:
                continue
            argument = node.args[0]
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                names.add(argument.value)
            elif isinstance(argument, ast.Name):
                names.update(literal_bindings.get(argument.id, set()))
    return names


def argparse_scripts() -> set[str]:
    discovered = set()
    roots = (SCRIPTS_DIR, DASHBOARD_DIR)
    for root in roots:
        for path in root.rglob("*.py"):
            relative = path.relative_to(REPO_ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=relative)
            if any(
                isinstance(node, ast.Call)
                and (
                    isinstance(node.func, ast.Name)
                    and node.func.id == "ArgumentParser"
                    or isinstance(node.func, ast.Attribute)
                    and node.func.attr == "ArgumentParser"
                )
                for node in ast.walk(tree)
            ):
                discovered.add(relative)
    return discovered
