#!/usr/bin/env python3
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from scenario_evidence import load_result, render_evidence


SCENARIO_ORDER = [
    "ownership_transfer",
    "rtgs_settlement",
    "regtech_compliance",
    "nl_to_verified",
    "no_mm_audit",
    "spec_code_verification_suite",
    "mumei_develop_audit",
    "smart_contract_audit",
    "blockchain_audit",
    "medical_device",
    "aviation_control",
    "merkle_tree_verification",
    "defi_invariant",
    "arklib_style_audit",
    "charter_gate_demo",
    "negative_controls_demo",
    "test_observation_demo",
    "self_correction_demo",
]
OPTIONAL_SCENARIOS = ["record_execution_demo", "go_summaries", "ts_summaries", "rust_summaries", "sol_summaries", "rust_bindings", "sol_bindings", "ts_bindings", "audit_summaries", "translation_validation", "ci_evidence_pack", "verify_recheck", "verify_attempt", "native_recheck", "evidence_identity", "evidence_check_accept", "evidence_compare", "native_attempt", "native_check", "native_artifact_recheck", "native_refined_attempt", "native_refined_widened_attempt", "verify_accept", "evidence_acceptance_eval", "evidence_fold_eval", "check_spec_health", "evidence_accept_list", "evidence_check_adapter", "evidence_check_attempt_acceptance", "evidence_check_list", "evidence_check_consistency", "native_accept", "native_evidence_recheck", "native_evidence_accept", "native_source_recheck", "native_exit_status_recheck", "native_exit_status_accept", "native_stdout_recheck", "native_stdout_accept", "native_stderr_recheck", "native_stderr_accept", "native_observations_accept", "native_observations_recheck", "native_object_accept", "native_object_recheck", "native_machine_tv_recheck", "native_machine_tv_branch_call_recheck", "native_machine_tv_bounded_loop_recheck", "native_machine_tv_f64_recheck", "native_machine_tv_composite_recheck", "evidence_check_schedule", "native_observations_recovery", "native_composite_attempt", "evidence_check", "summaries_plan", "summaries_attempt", "summaries_reuse_attempt", "verify_plan", "evidence_producer", "producer_signature_recovery", "agent_signature_sign", "claimbook_acceptance_gate", "schedule_export_gate", "semantic_gap_controls", "three_layer_spec_sqrt", "io_behavioral_refinement", "runtime_scheduler_mutation"]
LAYER_LABELS = {
    "l1_z3": "L1 / Z3",
    "l2_agent": "L2 / Agent",
    "l3_lean": "L3 / Lean",
}

ERROR_LINE_RE = re.compile(
    r"InvalidPreState|not exhaustive|Counter[- ]?example|counterexample|Verification failed|error",
    re.IGNORECASE,
)
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def load_json(path: Path) -> dict:
    return load_result(path)


def latest_result_path(reports_dir: Path, scenario: str) -> Path | None:
    latest = reports_dir / scenario / "latest" / "result.json"
    if latest.exists():
        return latest
    candidates = sorted((reports_dir / scenario).glob("*/result.json"), reverse=True)
    return candidates[0] if candidates else None


def density_values(data: dict) -> tuple[int, int, float]:
    density = data.get("proof_density", {})
    verified = int(density.get("verified", 0))
    total = int(density.get("total", 0))
    percentage = float(density.get("percentage", 0))
    return verified, total, percentage


def layer_density_values(data: dict, layer: str) -> tuple[int, int, float]:
    counted_statuses = {"PASS", "REJECTED", "CERTIFIED", "FAIL"}
    verified_statuses = {"PASS", "REJECTED", "CERTIFIED"}
    steps = data.get("layers", {}).get(layer, {}).get("steps", [])
    counted = [step for step in steps if step.get("status") in counted_statuses]
    total = len(counted)
    verified = sum(1 for step in counted if step.get("status") in verified_statuses)
    percentage = round((verified / total) * 100, 1) if total else 0.0
    return verified, total, percentage


def density_label(verified: int, total: int, percentage: float) -> str:
    if total == 0:
        return "N/A"
    return f"{percentage:g}% ({verified}/{total})"


def duration_seconds(step: dict) -> float:
    return float(step.get("duration_ms", 0)) / 1000


def duration_text(step: dict) -> str:
    return f"{duration_seconds(step):.2f}s"


def proof_density_bar(percentage: float, width: int = 20) -> str:
    filled = round(width * max(0, min(percentage, 100)) / 100)
    return "█" * filled + "░" * (width - filled)


def generated_at() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def relpath(path: Path, root: Path) -> str:
    try:
        return str(path.relative_to(root))
    except ValueError:
        return str(path)


def iter_steps(data: dict):
    for layer, payload in data.get("layers", {}).items():
        for step in payload.get("steps", []):
            yield layer, step


def total_duration_seconds(data: dict) -> float:
    return sum(duration_seconds(step) for _, step in iter_steps(data))


def rejected_failure_steps(data: dict) -> list[tuple[str, dict]]:
    return [
        (layer, step)
        for layer, step in iter_steps(data)
        if step.get("expect_failure") is True and step.get("status") == "REJECTED"
    ]


def rejected_step_subcommand(data: dict, step: dict) -> str:
    command = step.get("command")
    state_file = data.get("harness_state_file")
    output_file = step.get("output_file")
    if isinstance(state_file, str) and isinstance(output_file, str):
        log_path = Path(output_file)
        if not log_path.is_absolute():
            log_path = Path(state_file).parent / log_path
        first_line = read_optional(log_path).splitlines()[:1]
        if first_line and first_line[0].startswith("$ "):
            command = first_line[0][2:]

    if not isinstance(command, str):
        return "verify"
    pattern = re.compile(
        r"(?:^|[\s;&|])(?:\S*/)?mumei\s+"
        r"(?P<mumei>verify|controls|claims|charter|observe)(?=\s|$)"
        r"|(?:^|[\s;&|])(?:\S*/)?agent\s+(?P<agent>observe-tests)(?=\s|$)"
    )
    matches = list(pattern.finditer(command))
    if not matches:
        return "verify"
    match = matches[-1]
    return match.group("agent") or match.group("mumei")


def rejected_step_label(data: dict, step: dict) -> str:
    return {
        "controls": "mumei controls → WEAK SPEC DETECTED",
        "claims": "mumei claims → GATE REJECTED",
        "charter": "mumei charter → CHARTER REJECTED",
        "observe-tests": "observe-tests → TEST OBSERVATIONS REJECTED",
        "observe": "mumei observe → TEST OBSERVATIONS REJECTED",
    }.get(rejected_step_subcommand(data, step), "mumei verify → BUG DETECTED")


def strip_ansi(text: str) -> str:
    return ANSI_RE.sub("", text)


def narrative_failure_lines(data: dict, step_id: str) -> list[str]:
    event = (
        data.get("narrative", {})
        .get("steps", {})
        .get(step_id, {})
        .get("rejected", {})
    )
    if not isinstance(event, dict):
        return []
    return [line for line in event.get("follow_up", []) if line.strip()]


def extract_error_message(data: dict, step: dict) -> str:
    combined = strip_ansi(f"{step.get('stdout', '')}\n{step.get('stderr', '')}")
    lines = [line.rstrip() for line in combined.splitlines() if line.strip()]
    selected: list[str] = []
    seen: set[int] = set()
    for index, line in enumerate(lines):
        if not ERROR_LINE_RE.search(line):
            continue
        for offset in range(max(0, index - 1), min(len(lines), index + 3)):
            if offset not in seen:
                selected.append(lines[offset])
                seen.add(offset)
    if selected:
        return "\n".join(selected[:24])

    fallback = narrative_failure_lines(data, str(step.get("id", "")))
    if fallback:
        return "\n".join(fallback[:12])
    if lines:
        return "\n".join(lines[:12])
    return "_No stdout/stderr was captured for this rejected step._"


def read_optional(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def changed_indices(
    before: list[str],
    after: list[str],
    context: int = 3,
) -> tuple[set[int], set[int]]:
    matcher = difflib.SequenceMatcher(None, before, after)
    before_indices: set[int] = set()
    after_indices: set[int] = set()
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == "equal":
            continue
        before_indices.update(range(max(0, i1 - context), min(len(before), i2 + context)))
        after_indices.update(range(max(0, j1 - context), min(len(after), j2 + context)))
    return before_indices, after_indices


def numbered_snippet(text: str, indices: set[int], max_lines: int = 90) -> str:
    lines = text.splitlines()
    if not lines:
        return "_No code file found._"
    if not indices:
        indices = set(range(min(len(lines), max_lines)))

    chosen = sorted(indices)
    chunks: list[list[int]] = []
    for index in chosen:
        if not chunks or index != chunks[-1][-1] + 1:
            chunks.append([index])
        else:
            chunks[-1].append(index)

    rendered: list[str] = []
    for chunk in chunks:
        if rendered:
            rendered.append("...")
        for index in chunk:
            if len(rendered) >= max_lines:
                rendered.append("...")
                return "\n".join(rendered)
            rendered.append(f"{index + 1:>4}| {lines[index]}")
    return "\n".join(rendered)


def code_fence(content: str, language: str = "text") -> str:
    fence = "```"
    if "```" in content:
        fence = "````"
    return f"{fence}{language}\n{content}\n{fence}"


def scenario_code_paths(root: Path, scenario: str) -> tuple[Path, Path]:
    scenario_dir = root / "scenarios" / scenario
    if scenario == "record_execution_demo":
        return scenario_dir / "broken_contract.mm", scenario_dir / "local_contract.mm"
    if scenario == "blockchain_audit":
        return scenario_dir / "buggy_contract.mm", scenario_dir / "correct_contract.mm"
    if scenario == "charter_gate_demo":
        project_dir = scenario_dir / "project"
        return project_dir / "weakened_ensures.mm", project_dir / "correct.mm"
    if scenario == "negative_controls_demo":
        project_dir = scenario_dir / "project"
        return project_dir / "weak_spec.mm", project_dir / "strong_spec.mm"
    if scenario == "test_observation_demo":
        project_dir = scenario_dir / "project"
        return project_dir / "wrong_spec.json", project_dir / "aligned_spec.json"
    return scenario_dir / "buggy_code.mm", scenario_dir / "correct_code.mm"


def bug_detection_moment(data: dict, root: Path, heading: str, subheading: str) -> str:
    scenario = str(data.get("scenario", "unknown"))
    steps = rejected_failure_steps(data)
    before_path, after_path = scenario_code_paths(root, scenario)
    before_text = read_optional(before_path)
    after_text = read_optional(after_path)
    before_indices, after_indices = changed_indices(
        before_text.splitlines(),
        after_text.splitlines(),
    )
    diff = "\n".join(difflib.unified_diff(
        before_text.splitlines(),
        after_text.splitlines(),
        fromfile=relpath(before_path, root),
        tofile=relpath(after_path, root),
        lineterm="",
    ))

    lines = [heading, ""]
    if not steps:
        lines.append(
            "_No `expect_failure: true` step with `status: REJECTED` was found for this scenario._"
        )
        return "\n".join(lines)

    for index, (layer, step) in enumerate(steps):
        if len(steps) > 1:
            lines.extend([f"{subheading} Step {index + 1}: `{layer}/{step.get('id')}`", ""])
        if scenario == "record_execution_demo" and layer == "l2_agent":
            lines.extend([
                f"{subheading} Finite Python host-variant observation (not formal proof)",
                "",
                f"`{layer}/{step.get('id')}` violated a fixed reference check as expected.",
                "",
                code_fence(extract_error_message(data, step)),
                "",
                "The Python reference harness detected a host deviation. This is not "
                "local contract verification or model/implementation correspondence.",
                "",
            ])
            continue
        lines.extend([
            f"{subheading} BEFORE: LLM alone (bug missed)",
            "",
            f"`{relpath(before_path, root)}`",
            "",
            code_fence(numbered_snippet(before_text, before_indices)),
            "",
            f"{subheading} {rejected_step_label(data, step)}",
            "",
            f"`{layer}/{step.get('id')}` rejected as expected.",
            "",
            code_fence(extract_error_message(data, step)),
            "",
            f"{subheading} AFTER: LLM + mumei (bug caught)",
            "",
            f"`{relpath(after_path, root)}`",
            "",
            code_fence(numbered_snippet(after_text, after_indices)),
        ])
        if diff:
            lines.extend([
                "",
                f"{subheading} BEFORE → AFTER diff",
                "",
                code_fence(diff, "diff"),
            ])
        lines.append("")
    return "\n".join(lines).rstrip()


def render_proof_density_markdown(data: dict) -> str:
    verified, total, percentage = density_values(data)
    lines = [
        "## Proof Density",
        "",
        f"- Verified atoms/steps: **{verified}**",
        f"- Total atoms/steps: **{total}**",
        f"- Percentage: **{percentage:g}%**",
        f"- Visual: `{proof_density_bar(percentage)}`",
    ]
    if "l3_lean" in data.get("layers", {}):
        lean_verified, lean_total, lean_percentage = layer_density_values(data, "l3_lean")
        lines.append(
            f"- Lean proof coverage: **{density_label(lean_verified, lean_total, lean_percentage)}**"
        )
    return "\n".join(lines)


def compliance_values(data: dict) -> tuple[str, int, int]:
    compliance = data.get("harness_contract_compliance", {})
    if not isinstance(compliance, dict):
        return "N/A", 0, 0
    return (
        str(compliance.get("status", "N/A")),
        int(compliance.get("passed", 0)),
        int(compliance.get("total", 0)),
    )


def compliance_label(data: dict) -> str:
    status, passed, total = compliance_values(data)
    if total == 0:
        return status
    return f"{status} ({passed}/{total})"


def intent_fidelity_label(data: dict) -> str:
    summary = data.get("intent_fidelity_summary", {})
    if not isinstance(summary, dict):
        return "N/A"
    status = str(summary.get("status", "N/A"))
    score = summary.get("score")
    criteria_total = int(summary.get("criteria_total", 0) or 0)
    criteria_passed = int(summary.get("criteria_passed", 0) or 0)
    parts = [status]
    if score is not None:
        try:
            parts.append(f"score {float(score):.2f}")
        except (TypeError, ValueError):
            parts.append(f"score {score}")
    if criteria_total:
        parts.append(f"{criteria_passed}/{criteria_total} criteria")
    return " · ".join(parts)


def claim_book_label(data: dict) -> str:
    if "claim_book" not in data:
        return "N/A"
    claim_book = data.get("claim_book")
    if not isinstance(claim_book, dict):
        return "unavailable"
    entries = claim_book.get("entries", [])
    if not isinstance(entries, list):
        return "unavailable"
    ok_entries = [
        entry for entry in entries
        if isinstance(entry, dict) and entry.get("status") == "ok"
    ]
    if not ok_entries:
        statuses = {
            entry.get("status")
            for entry in entries
            if isinstance(entry, dict)
        }
        return "skipped" if statuses == {"skipped"} else "unavailable"
    totals = claim_book.get("totals", {})
    if not isinstance(totals, dict):
        totals = {}
    grades = totals.get("by_effective_grade", {})
    freshness = totals.get("by_freshness", {})
    if not isinstance(grades, dict):
        grades = {}
    if not isinstance(freshness, dict):
        freshness = {}
    g4plus = int(grades.get("G4", 0) or 0) + int(grades.get("G5", 0) or 0)
    total = int(totals.get("total", 0) or 0)
    drifted = int(freshness.get("drifted", 0) or 0)
    uncertified = int(freshness.get("uncertified", 0) or 0)
    return f"{g4plus}/{total} machine-sealed · {drifted} drifted · {uncertified} uncertified"


def charter_gate_label(data: dict) -> str:
    charter_gate = data.get("charter_gate")
    if not isinstance(charter_gate, dict):
        return "N/A"
    totals = charter_gate.get("totals", {})
    if not isinstance(totals, dict):
        return "unavailable"
    checks = int(totals.get("checks", 0) or 0)
    passed = int(totals.get("passed", 0) or 0)
    failed = int(totals.get("failed", 0) or 0)
    statuses = totals.get("by_atom_status", {})
    if not isinstance(statuses, dict):
        statuses = {}
    status_text = " · ".join(
        f"{status}: {count}"
        for status, count in sorted(statuses.items())
        if isinstance(status, str) and int(count or 0) > 0
    )
    label = f"{passed}/{checks} checks passed · {failed} failed"
    return f"{label} · {status_text}" if status_text else label


def render_artifact_contract_payloads(data: dict) -> str:
    payloads = data.get("artifact_payloads", {})
    if not isinstance(payloads, dict) or not payloads:
        return ""
    lines = [
        "### Artifact payloads",
        "",
        "| Artifact | Contract evidence |",
        "| --- | --- |",
    ]
    for artifact in data.get("artifacts", []):
        payload = payloads.get(artifact)
        if payload is None:
            continue
        evidence = "captured"
        if isinstance(payload, dict):
            if "error" in payload:
                evidence = f"error: {payload['error']}"
            elif "certificate_hash" in payload:
                evidence = f"proof certificate `{payload.get('certificate_hash')}`"
            elif "all_verified" in payload:
                evidence = f"proof certificate all_verified={payload.get('all_verified')}"
            elif payload.get("scenario"):
                evidence = f"harness state for `{payload.get('scenario')}`"
            elif payload.get("type") == "text":
                evidence = "text preview captured"
            elif "atoms" in payload:
                atoms = payload.get("atoms")
                count = len(atoms) if isinstance(atoms, list) else "unknown"
                evidence = f"structured spec with {count} atom(s)"
        evidence_text = str(evidence).replace("|", "\\|")
        lines.append(f"| `{artifact}` | {evidence_text} |")
    return "\n".join(lines)


def render_harness_contract_markdown(data: dict) -> str:
    contract = data.get("harness_contract")
    if not isinstance(contract, dict):
        return ""

    compliance = data.get("harness_contract_compliance", {})
    lines = [
        "## Harness Contract",
        "",
        f"- Compliance: **{compliance_label(data)}**",
        f"- Policy: `{contract.get('policy', 'unspecified')}`",
        f"- Acceptance path: `{', '.join(str(item) for item in contract.get('acceptance_path', []))}`",
        f"- State directory: `{contract.get('state_dir', 'unspecified')}`",
        f"- State file: `{contract.get('state_file', data.get('harness_state_file', 'unspecified'))}`",
        f"- Intent: {contract.get('intent', '_Not specified_')}",
    ]
    if isinstance(compliance, dict) and isinstance(compliance.get("checks"), list):
        lines.extend([
            "",
            "### Compliance checks",
            "",
            "| Check | Result |",
            "| --- | --- |",
        ])
        for check in compliance["checks"]:
            if not isinstance(check, dict):
                continue
            result = "PASS" if check.get("passed") else "ATTENTION"
            name = str(check.get("name", "")).replace("|", "\\|")
            lines.append(f"| {name} | {result} |")
    artifact_contracts = contract.get("artifact_contracts", [])
    if isinstance(artifact_contracts, list) and artifact_contracts:
        lines.extend(["", "### Artifact contracts"])
        for item in artifact_contracts:
            lines.append(f"- {item}")

    stage_rows: list[str] = []
    for layer, step in iter_steps(data):
        if not any(key in step for key in ("harness_stage", "artifact_contract", "verifier_gate")):
            continue
        stage = str(step.get("harness_stage", ""))
        gate = str(step.get("verifier_gate", "")).replace("|", "\\|")
        artifacts = step.get("artifact_contract", step.get("artifacts", []))
        if isinstance(artifacts, list):
            artifact_text = ", ".join(str(item) for item in artifacts) or "-"
        else:
            artifact_text = str(artifacts)
        stage_rows.append(
            f"| {LAYER_LABELS.get(layer, layer)} | {stage} | {artifact_text} | {gate} |"
        )
    if stage_rows:
        lines.extend([
            "",
            "### Stage gates",
            "",
            "| Layer | Harness stage | Artifact contract | Verifier gate |",
            "| --- | --- | --- | --- |",
            *stage_rows,
        ])
    intent_fidelity = data.get("intent_fidelity")
    if isinstance(intent_fidelity, dict):
        lines.extend([
            "",
            "### Intent fidelity",
            "",
            f"- Summary: **{intent_fidelity_label(data)}**",
            f"- Source intent: {intent_fidelity.get('source_intent', '_Not specified_')}",
        ])
        success_criteria = intent_fidelity.get("success_criteria", [])
        if isinstance(success_criteria, list) and success_criteria:
            lines.append("- Success criteria:")
            for item in success_criteria:
                lines.append(f"  - {item}")
        if intent_fidelity.get("drift_risk"):
            lines.append(f"- Drift risk: {intent_fidelity['drift_risk']}")
    evidence = data.get("verification_evidence", [])
    if isinstance(evidence, list) and evidence:
        lines.extend([
            "",
            "### Verification evidence",
            "",
            "| Layer | Step | Status | Harness stage | Artifacts | Log |",
            "| --- | --- | --- | --- | --- | --- |",
        ])
        for item in evidence:
            if not isinstance(item, dict):
                continue
            artifacts = item.get("artifacts", [])
            artifact_text = ", ".join(str(artifact) for artifact in artifacts) if isinstance(artifacts, list) else str(artifacts)
            lines.append(
                f"| {item.get('layer', '')} | {item.get('step', '')} | {item.get('status', '')} | "
                f"{item.get('harness_stage', '')} | {artifact_text or '-'} | `{item.get('log_file', '')}` |"
            )
    artifact_payload_markdown = render_artifact_contract_payloads(data)
    if artifact_payload_markdown:
        lines.extend(["", artifact_payload_markdown])
    return "\n".join(lines)


def render_layer_breakdown_markdown(data: dict) -> str:
    lines = [
        "## Layer Breakdown",
        "",
        "| Layer | Step | Result | Duration |",
        "| --- | --- | --- | ---: |",
    ]
    step_count = 0
    for layer, step in iter_steps(data):
        step_count += 1
        label = LAYER_LABELS.get(layer, layer)
        status = step.get("display_status") or step.get("status", "UNKNOWN")
        name = str(step.get("name", step.get("id", ""))).replace("|", "\\|")
        lines.append(f"| {label} | {name} | {status} | {duration_text(step)} |")
    if step_count == 0:
        lines.append("| _No layer steps were recorded._ |  |  |  |")
    return "\n".join(lines)


def render_claim_book_markdown(data: dict) -> str:
    claim_book = data.get("claim_book", {})
    entries = claim_book.get("entries", []) if isinstance(claim_book, dict) else []
    lines = [
        "## Claim Book",
        "",
        "| Step | Status | Claims | G4+ | G1 | G0 | Fresh | Drifted | Uncertified | Incomplete | Lowest grade |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        step = str(entry.get("step", "")).replace("|", "\\|")
        status = str(entry.get("status", "unavailable"))
        if status == "ok":
            grades = entry.get("by_effective_grade", {})
            freshness = entry.get("by_freshness", {})
            grades = grades if isinstance(grades, dict) else {}
            freshness = freshness if isinstance(freshness, dict) else {}
            values = [
                str(entry.get("total", 0)),
                str(int(grades.get("G4", 0) or 0) + int(grades.get("G5", 0) or 0)),
                str(grades.get("G1", 0)),
                str(grades.get("G0", 0)),
                str(freshness.get("fresh", 0)),
                str(freshness.get("drifted", 0)),
                str(freshness.get("uncertified", 0)),
                str(entry.get("incomplete", 0)),
                str(entry.get("lowest_effective_grade") or "-"),
            ]
        else:
            detail = str(entry.get("detail", "")).replace("|", "\\|").replace("\n", " ")
            if detail:
                status = f"{status}: {detail}"
            values = ["-"] * 9
        lines.append(f"| {step} | {status} | {' | '.join(values)} |")
    lines.extend([
        "",
        "Informational: the Claim Book does not change the scenario status.",
    ])
    return "\n".join(lines)


def render_charter_gate_markdown(data: dict) -> str:
    charter_gate = data.get("charter_gate", {})
    entries = charter_gate.get("entries", []) if isinstance(charter_gate, dict) else []
    lines = [
        "## Charter Gate",
        "",
        "| Step | Entry status | Gate status | Lock status | Atom statuses |",
        "| --- | --- | --- | --- | --- |",
    ]
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        step = str(entry.get("step", "")).replace("|", "\\|")
        entry_status = str(entry.get("status", "unavailable"))
        detail = str(entry.get("detail", "")).replace("|", "\\|").replace("\n", " ")
        if detail:
            entry_status = f"{entry_status}: {detail}"
        gate_status = str(entry.get("gate_status") or "-")
        lock_status = str(entry.get("lock_status") or "-")
        atoms = entry.get("atoms", [])
        atom_statuses = []
        for atom in atoms if isinstance(atoms, list) else []:
            if not isinstance(atom, dict):
                continue
            name = str(atom.get("name", ""))
            charter = str(atom.get("charter", ""))
            status = str(atom.get("status", "unknown"))
            grade = atom.get("effective_grade")
            label = f"{name} (`{charter}`): {status}"
            if isinstance(grade, str):
                label += f" ({grade})"
            atom_statuses.append(label.replace("|", "\\|"))
        lines.append(
            f"| {step} | {entry_status} | {gate_status} | {lock_status} | "
            f"{'; '.join(atom_statuses) if atom_statuses else '-'} |"
        )
    lines.extend([
        "",
        f"- Highlights: {charter_gate_label(data)}",
    ])
    return "\n".join(lines)


def render_negative_controls_markdown(data: dict) -> str:
    negative_controls = data.get("negative_controls")
    if not isinstance(negative_controls, dict):
        return ""

    entries = negative_controls.get("entries", [])
    entries = entries if isinstance(entries, list) else []
    lines = [
        "## Negative Controls",
        "",
        "| Step | Step status | Atom | Atom status | Tested | Killed | Survived | Unanalyzable | Surviving mutants |",
        "| --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        step = str(entry.get("step", "")).replace("|", "\\|").replace("\n", " ")
        step_status = str(entry.get("status", "unavailable"))
        atoms = entry.get("atoms", [])
        atoms = atoms if isinstance(atoms, list) else []
        if not atoms:
            detail = str(entry.get("detail", "")).replace("|", "\\|").replace("\n", " ")
            status_text = f"{step_status}: {detail}" if detail else step_status
            lines.append(f"| {step} | {status_text} | - | - | - | - | - | - | - |")
            continue
        for atom in atoms:
            if not isinstance(atom, dict):
                continue
            name = str(atom.get("name", "")).replace("|", "\\|").replace("\n", " ")
            status = str(atom.get("status", "unavailable"))
            tested = atom.get("tested", "-")
            killed = atom.get("killed", "-")
            survived = atom.get("survived", "-")
            unanalyzable = atom.get("unanalyzable", "-")
            surviving = atom.get("surviving", [])
            surviving_text = (
                ", ".join(
                    f"`{mutant_id}`"
                    for mutant_id in surviving
                    if isinstance(mutant_id, str)
                )
                if isinstance(surviving, list)
                else ""
            )
            if not surviving_text:
                surviving_text = "-"
            lines.append(
                f"| {step} | {step_status} | {name} | {status} | {tested} | "
                f"{killed} | {survived} | {unanalyzable} | {surviving_text} |"
            )

    totals = negative_controls.get("totals", {})
    totals = totals if isinstance(totals, dict) else {}
    step_statuses = totals.get("by_step_status", {})
    step_statuses = step_statuses if isinstance(step_statuses, dict) else {}
    atom_statuses = totals.get("by_atom_status", {})
    atom_statuses = atom_statuses if isinstance(atom_statuses, dict) else {}
    step_text = ", ".join(
        f"{status}: {count}"
        for status, count in sorted(step_statuses.items())
        if isinstance(status, str)
    )
    atom_text = ", ".join(
        f"{status}: {count}"
        for status, count in sorted(atom_statuses.items())
        if isinstance(status, str)
    )
    steps = totals.get("steps", len(entries))
    atoms = totals.get("atoms", 0)
    survivors = totals.get("surviving_mutants", 0)
    summary = f"- Totals: {steps} steps"
    if step_text:
        summary += f" ({step_text})"
    summary += f"; {atoms} atoms"
    if atom_text:
        summary += f" ({atom_text})"
    summary += f"; {survivors} surviving mutant"
    if survivors != 1:
        summary += "s"
    summary += "."
    lines.extend(["", summary])
    if not entries:
        lines.extend(["", "No negative-control checks were recorded."])
    return "\n".join(lines)


def render_test_observations_markdown(data: dict) -> str:
    observations = data.get("test_observations")
    if not isinstance(observations, dict):
        return ""

    entries = observations.get("entries", [])
    entries = entries if isinstance(entries, list) else []
    lines = [
        "## Test Observations",
        "",
        "| Step | Status | Verdict totals | Contradictions |",
        "| --- | --- | --- | ---: |",
    ]
    contradiction_count = 0
    entry_contradictions = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        step = str(entry.get("step", "")).replace("|", "\\|").replace("\n", " ")
        status = str(entry.get("status", "unavailable"))
        totals = entry.get("verdict_totals", {})
        totals = totals if isinstance(totals, dict) else {}
        verdict_text = ", ".join(
            f"{verdict}: {count}"
            for verdict, count in sorted(totals.items())
            if isinstance(verdict, str) and isinstance(count, int) and count
        )
        contradictions = entry.get("contradictions", [])
        contradictions = [
            contradiction for contradiction in contradictions
            if isinstance(contradiction, dict)
        ] if isinstance(contradictions, list) else []
        lines.append(
            f"| {step} | {status} | {verdict_text or 'no observations'} | "
            f"{len(contradictions)} |"
        )
        if contradictions:
            entry_contradictions.append((step, contradictions))
        for contradiction in contradictions:
            contradiction_count += 1

    for step, contradictions in entry_contradictions:
        lines.extend(["", f"### Contradictions in {step}", ""])
        for contradiction in contradictions:
            target = str(contradiction.get("target", "")).replace("|", "\\|")
            test = str(contradiction.get("test", "")).replace("|", "\\|")
            file_name = str(contradiction.get("file", "")).replace("|", "\\|")
            line_number = contradiction.get("line")
            location = (
                f"{file_name}:{line_number}"
                if isinstance(line_number, int) and not isinstance(line_number, bool)
                else file_name or "unknown location"
            )
            verdict = str(contradiction.get("verdict", "unknown"))
            lines.append(
                f"- `{target}` / `{test}` (`{location}`): `{verdict}`"
            )

    if not entries:
        lines.extend(["", "_No test-observation checks were recorded._"])
    elif contradiction_count == 0:
        lines.extend(["", "No contradictions or admitted rejections were recorded."])

    totals = observations.get("totals", {})
    totals = totals if isinstance(totals, dict) else {}
    aggregate_verdicts = totals.get("verdicts", {})
    aggregate_verdicts = aggregate_verdicts if isinstance(aggregate_verdicts, dict) else {}
    aggregate_text = ", ".join(
        f"{verdict}: {count}"
        for verdict, count in sorted(aggregate_verdicts.items())
        if isinstance(verdict, str) and isinstance(count, int) and count
    )
    lines.extend([
        "",
        f"- Totals: {totals.get('steps', len(entries))} steps; "
        f"{aggregate_text or 'no verdicts'}; "
        f"{totals.get('contradictions', contradiction_count)} contradicting results.",
    ])
    return "\n".join(lines)


def render_duration_markdown(data: dict) -> str:
    lines = [
        "## Duration",
        "",
        f"- Total recorded step time: **{total_duration_seconds(data):.2f}s**",
        "",
        "| Step | Duration |",
        "| --- | ---: |",
    ]
    for _, step in iter_steps(data):
        name = str(step.get("name", step.get("id", ""))).replace("|", "\\|")
        lines.append(f"| {name} | {duration_text(step)} |")
    return "\n".join(lines)


def render_bug_detection_markdown(data: dict, root: Path) -> str:
    narrative = data.get("narrative", {})
    before = narrative.get("before", "_No BEFORE narrative was provided._")
    after = narrative.get("after", "_No AFTER narrative was provided._")
    return "\n".join([
        "## Bug Detection",
        "",
        "### Narrative",
        "",
        f"- Before: {before}",
        f"- After: {after}",
        "",
        bug_detection_moment(data, root, "### Evidence", "####"),
    ]).rstrip()


def render_scenario_markdown(data: dict, root: Path) -> str:
    lines = [
        f"# Mumei Verification Report: {data.get('scenario_name', data.get('scenario'))}",
        "",
        f"Generated: {generated_at()}",
        "",
        f"Scenario: `{data.get('scenario')}`",
        f"Overall status: {data.get('overall_status', 'UNKNOWN')}",
        "",
        render_bug_detection_markdown(data, root),
        "",
        render_proof_density_markdown(data),
    ]
    if "claim_book" in data:
        lines.extend(["", render_claim_book_markdown(data)])
    if "evidence_summary" in data or "external_check_freshness" in data:
        lines.extend(["", render_evidence(data)])
    if "charter_gate" in data:
        lines.extend(["", render_charter_gate_markdown(data)])
    negative_controls_markdown = render_negative_controls_markdown(data)
    if negative_controls_markdown:
        lines.extend(["", negative_controls_markdown])
    test_observations_markdown = render_test_observations_markdown(data)
    if test_observations_markdown:
        lines.extend(["", test_observations_markdown])
    lines.extend([
        "",
        render_harness_contract_markdown(data),
        "",
        render_layer_breakdown_markdown(data),
        "",
        render_duration_markdown(data),
        "",
    ])
    return "\n".join(lines)


def write_scenario_markdown(result_path: Path, root: Path, output_path: Path | None = None) -> Path:
    data = load_json(result_path)
    target = output_path or result_path.parent / "report.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render_scenario_markdown(data, root), encoding="utf-8")
    return target


def write_summary(
    reports_dir: Path,
    output_path: Path,
    scenarios: list[str],
    require_all: bool,
) -> int:
    rows: list[tuple[str, str, int, int, float, str, str, str, str]] = []
    evidence_rows: list[str] = []
    missing: list[str] = []
    for scenario in scenarios:
        result_path = latest_result_path(reports_dir, scenario)
        if result_path is None:
            missing.append(scenario)
            continue
        data = load_json(result_path)
        if "evidence_summary" in data:
            evidence = data["evidence_summary"]
            evidence_rows.append(f"- `{scenario}`: required evidence **{evidence['status']}**; {len(evidence['unverified_connections'])} unverified connections. Not an application safety grade.")
        verified, total, percentage = density_values(data)
        lean_density = "N/A"
        if "l3_lean" in data.get("layers", {}):
            lean_density = density_label(*layer_density_values(data, "l3_lean"))
        rows.append((
            scenario,
            str(data.get("overall_status", "UNKNOWN")),
            verified,
            total,
            percentage,
            lean_density,
            compliance_label(data),
            intent_fidelity_label(data),
            claim_book_label(data),
        ))

    lines = [
        "# Mumei Demo Summary",
        "",
        f"Generated: {generated_at()}",
        "",
        "| Scenario | Overall status | Verified | Total | Proof density | Lean proof coverage | Harness contract compliance | Intent fidelity | Claim Book |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |",
    ]
    for scenario, status, verified, total, percentage, lean_density, compliance, intent_fidelity, claim_book in rows:
        lines.append(
            f"| `{scenario}` | {status} | {verified} | {total} | {percentage:g}% | {lean_density} | {compliance} | {intent_fidelity} | {claim_book} |"
        )
    if evidence_rows:
        lines.extend(["", "## Scenario Evidence", "", *evidence_rows])
    if missing:
        lines.extend(["", "## Missing results", ""])
        lines.extend(f"- `{scenario}`" for scenario in missing)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Summary written to {output_path}")
    if missing and require_all:
        print(f"Missing result.json for: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


def write_highlights(
    root: Path,
    reports_dir: Path,
    output_path: Path,
    scenarios: list[str],
    require_all: bool,
) -> int:
    missing: list[str] = []
    lines = [
        "# Mumei Demo Bug Detection Highlights",
        "",
        f"Generated: {generated_at()}",
        "",
    ]
    for scenario in scenarios:
        result_path = latest_result_path(reports_dir, scenario)
        if result_path is None:
            missing.append(scenario)
            continue
        data = load_json(result_path)
        verified, total, percentage = density_values(data)
        lines.extend([
            f"## {data.get('scenario_name', scenario)}",
            "",
            f"- Scenario: `{scenario}`",
            f"- Overall status: {data.get('overall_status', 'UNKNOWN')}",
            f"- Proof density: {percentage:g}% ({verified}/{total} atoms)",
        ])
        if "l3_lean" in data.get("layers", {}):
            lines.append(f"- Lean proof coverage: {density_label(*layer_density_values(data, 'l3_lean'))}")
        lines.append(f"- Harness contract compliance: {compliance_label(data)}")
        lines.append(f"- Intent fidelity: {intent_fidelity_label(data)}")
        lines.append(f"- Claim Book: {claim_book_label(data)}")
        if "charter_gate" in data:
            lines.append(f"- Charter Gate: {charter_gate_label(data)}")
        if "evidence_summary" in data:
            lines.append(f"- Required scenario evidence: {data['evidence_summary']['status']} (not an application safety grade)")
        lines.extend([
            "",
            bug_detection_moment(data, root, "### Bug Detection Moment", "####"),
            "",
        ])

    if missing:
        lines.extend(["## Missing results", ""])
        lines.extend(f"- `{scenario}`" for scenario in missing)
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Highlights written to {output_path}")
    if missing and require_all:
        print(f"Missing result.json for: {', '.join(missing)}", file=sys.stderr)
        return 1
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Render a Mumei demo result.")
    parser.add_argument("result_json", nargs="?", help="Path to result.json")
    parser.add_argument("--format", choices=("table", "json", "markdown"), default="table")
    parser.add_argument(
        "--summary",
        action="store_true",
        help="Aggregate latest scenario result.json files into dashboard/summary.md",
    )
    parser.add_argument(
        "--highlights",
        action="store_true",
        help="Aggregate bug detection moments into dashboard/highlights.md",
    )
    parser.add_argument(
        "--reports-dir",
        default="reports",
        help="Directory containing scenario reports",
    )
    parser.add_argument(
        "--output",
        default="dashboard/summary.md",
        help="Summary markdown output path",
    )
    parser.add_argument(
        "--highlights-output",
        default="dashboard/highlights.md",
        help="Highlights markdown output path",
    )
    parser.add_argument(
        "--report-output",
        help="Scenario markdown output path; defaults to report.md next to result_json",
    )
    parser.add_argument(
        "--scenarios",
        nargs="*",
        default=SCENARIO_ORDER,
        help="Scenario names to include in summary; defaults exclude optional targets: " + ", ".join(OPTIONAL_SCENARIOS),
    )
    parser.add_argument(
        "--require-all",
        action="store_true",
        help="Return a non-zero exit code when any requested scenario result is missing",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    root = Path(__file__).resolve().parent.parent
    if args.summary or args.highlights:
        reports_dir = Path(args.reports_dir)
        if not reports_dir.is_absolute():
            reports_dir = root / reports_dir
        status = 0
        if args.summary:
            output_path = Path(args.output)
            if not output_path.is_absolute():
                output_path = root / output_path
            status |= write_summary(
                reports_dir,
                output_path,
                list(args.scenarios),
                args.require_all,
            )
        if args.highlights:
            highlights_path = Path(args.highlights_output)
            if not highlights_path.is_absolute():
                highlights_path = root / highlights_path
            status |= write_highlights(
                root,
                reports_dir,
                highlights_path,
                list(args.scenarios),
                args.require_all,
            )
        return status

    if not args.result_json:
        parser.error("result_json is required unless --summary or --highlights is used")

    result_path = Path(args.result_json)
    if args.format == "json":
        data = load_json(result_path)
        report = {
            "scenario": data.get("scenario"),
            "overall_status": data.get("overall_status"),
            "proof_density": data.get("proof_density"),
            "artifacts": data.get("artifacts", []),
        }
        if "evidence_summary" in data:
            report["evidence_summary"] = data["evidence_summary"]
        if "external_check_freshness" in data:
            report["external_check_freshness"] = data["external_check_freshness"]
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0

    report_output = Path(args.report_output) if args.report_output else None
    if report_output and not report_output.is_absolute():
        report_output = root / report_output
    if args.format == "markdown":
        if report_output is None:
            report_path = write_scenario_markdown(result_path, root, None)
            print(f"Markdown report written to {report_path}")
        else:
            data = load_json(result_path)
            markdown = render_scenario_markdown(data, root)
            report_output.parent.mkdir(parents=True, exist_ok=True)
            report_output.write_text(markdown, encoding="utf-8")
            print(f"Markdown report written to {report_output}")
        return 0

    return subprocess.run(
        [sys.executable, str(root / "dashboard" / "cli_report.py"), str(result_path)],
        check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
