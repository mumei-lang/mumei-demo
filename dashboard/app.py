from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from scenario_evidence import external_claim_artifacts, load_result, render_evidence

st = None

SCENARIOS = ROOT / "scenarios"
REPORTS = ROOT / "reports"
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


def scenario_names() -> list[str]:
    names = sorted(
        path.name for path in SCENARIOS.iterdir()
        if path.is_dir() and path.name != "_template"
    )
    ordered = [name for name in SCENARIO_ORDER + OPTIONAL_SCENARIOS if name in names]
    return ordered + [name for name in names if name not in ordered]


def verification_labels(data: dict) -> tuple[str, str, str]:
    """Classify proof layers or bounded routes for captions and density metrics."""
    narrative = data.get("narrative")
    if isinstance(narrative, dict):
        audit_status = narrative.get("audit_status")
        if isinstance(audit_status, str) and audit_status:
            return (
                f"{audit_status} (bounded route; not a Z3/Lean proof)",
                "Route Steps",
                "route steps",
            )

    layers = data.get("layers", {})
    layer_names = set(layers) if isinstance(layers, dict) else set()
    if layer_names and layer_names <= {"l1_summaries"}:
        return (
            "DECLARED EVIDENCE (not a Z3/Lean proof)",
            "Route Steps",
            "route steps",
        )
    if "l3_lean" in layer_names:
        return "Z3 + Lean 4", "Proof Density", "atoms"
    if "l1_z3" in layer_names:
        return "Z3 Only", "Proof Density", "atoms"
    return "NO Z3/LEAN PROOF LAYER (route steps)", "Route Steps", "route steps"


def cross_scenario_density_rows(
    items: list[tuple[str, dict]],
) -> tuple[list[dict], list[dict]]:
    """Split (scenario, result) pairs into (proof-density rows, bounded route-step rows)."""
    proof_rows = []
    route_rows = []
    for name, item in items:
        row = {
            "scenario": name,
            "density": item.get("proof_density", {}).get("percentage", 0),
        }
        if verification_labels(item)[1] == "Proof Density":
            proof_rows.append(row)
        else:
            route_rows.append(row)
    return proof_rows, route_rows


def latest_result(scenario: str) -> Path | None:
    latest = REPORTS / scenario / "latest" / "result.json"
    if latest.exists():
        return latest
    candidates = sorted((REPORTS / scenario).glob("*/result.json"), reverse=True)
    return candidates[0] if candidates else None


def load_json(path: Path) -> dict:
    return load_result(path)


def layer_density_values(data: dict, layer: str) -> tuple[int, int, float]:
    counted_statuses = {"PASS", "REJECTED", "CERTIFIED", "FAIL"}
    verified_statuses = {"PASS", "REJECTED", "CERTIFIED"}
    steps = data.get("layers", {}).get(layer, {}).get("steps", [])
    counted = [step for step in steps if step.get("status") in counted_statuses]
    total = len(counted)
    verified = sum(1 for step in counted if step.get("status") in verified_statuses)
    percentage = round((verified / total) * 100, 1) if total else 0.0
    return verified, total, percentage


def compliance_label(data: dict) -> str:
    compliance = data.get("harness_contract_compliance", {})
    if not isinstance(compliance, dict):
        return "N/A"
    total = int(compliance.get("total", 0) or 0)
    status = str(compliance.get("status", "N/A"))
    if total == 0:
        return status
    return f"{status} ({int(compliance.get('passed', 0) or 0)}/{total})"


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


def artifact_payload_summary(payload: object) -> str:
    if not isinstance(payload, dict):
        return "captured"
    if "error" in payload:
        return f"error: {payload['error']}"
    if "certificate_hash" in payload:
        return f"proof certificate {payload['certificate_hash']}"
    if "all_verified" in payload:
        return f"proof certificate all_verified={payload['all_verified']}"
    if payload.get("scenario"):
        return f"harness state for {payload.get('scenario')}"
    if payload.get("type") == "text":
        return "text preview captured"
    if "atoms" in payload:
        atoms = payload.get("atoms")
        count = len(atoms) if isinstance(atoms, list) else "unknown"
        return f"structured spec with {count} atom(s)"
    return "captured"


def render_spec_code_mapping(data: dict) -> None:
    st.subheader("Specification-Code Mapping")
    spec_code_mapping = data.get("spec_code_mapping", [])
    if not spec_code_mapping:
        for artifact in data.get("artifacts", []):
            payload = data.get("artifact_payloads", {}).get(artifact)
            if isinstance(payload, dict) and payload.get("spec_code_mapping"):
                spec_code_mapping = payload["spec_code_mapping"]
                break

    if spec_code_mapping:
        for mapping in spec_code_mapping:
            if not isinstance(mapping, dict):
                continue
            status_icon = {
                "passed": "✅",
                "failed": "❌",
                "unknown": "⚠️",
            }.get(mapping.get("verification_status", "unknown"), "⚠️")
            confidence = float(mapping.get("confidence", 0) or 0)
            label = (
                f"{status_icon} {mapping.get('spec_description', 'Unnamed specification')} "
                f"(confidence: {confidence:.2f})"
            )

            with st.expander(label):
                st.write(f"**Spec Item ID:** {mapping.get('spec_item_id', 'N/A')}")
                if mapping.get("requires_clause"):
                    st.code(
                        f"requires: {mapping['requires_clause']}",
                        language="mumei",
                    )
                if mapping.get("ensures_clause"):
                    st.code(
                        f"ensures: {mapping['ensures_clause']}",
                        language="mumei",
                    )

                loc = mapping.get("code_location", {})
                if not isinstance(loc, dict):
                    loc = {}
                if loc.get("line", 0) > 0:
                    st.caption(
                        f"Code location: Line {loc.get('line')}, Column {loc.get('col', '?')}"
                    )
                st.write(
                    "**Verification Status:** "
                    f"{mapping.get('verification_status', 'unknown')}"
                )
    else:
        st.info("No specification-code mapping available.")


def render_harness_contract(data: dict) -> None:
    contract = data.get("harness_contract")
    if not isinstance(contract, dict):
        return

    st.subheader("Harness Contract")
    compliance = data.get("harness_contract_compliance", {})
    status = compliance.get("status", "N/A") if isinstance(compliance, dict) else "N/A"
    st.metric("Harness Contract Compliance", compliance_label(data))
    st.markdown(f"**Policy:** `{contract.get('policy', 'unspecified')}`")
    st.markdown(f"**Acceptance path:** `{', '.join(str(item) for item in contract.get('acceptance_path', []))}`")
    st.markdown(f"**State directory:** `{contract.get('state_dir', 'unspecified')}`")
    st.markdown(f"**State file:** `{contract.get('state_file', data.get('harness_state_file', 'unspecified'))}`")
    st.markdown(f"**Intent:** {contract.get('intent', '_Not specified_')}")

    if status != "COMPLIANT":
        st.warning("Harness contract metadata needs attention.")
    if isinstance(compliance, dict) and isinstance(compliance.get("checks"), list):
        st.table([
            {
                "check": check.get("name", ""),
                "result": "PASS" if check.get("passed") else "ATTENTION",
            }
            for check in compliance["checks"]
            if isinstance(check, dict)
        ])

    artifact_contracts = contract.get("artifact_contracts", [])
    if isinstance(artifact_contracts, list) and artifact_contracts:
        with st.expander("Artifact Contracts", expanded=True):
            for item in artifact_contracts:
                st.markdown(f"- {item}")

    intent_fidelity = data.get("intent_fidelity")
    if isinstance(intent_fidelity, dict):
        with st.expander("Intent Fidelity", expanded=True):
            st.metric("Intent Fidelity", intent_fidelity_label(data))
            st.markdown(f"**Source intent:** {intent_fidelity.get('source_intent', 'N/A')}")
            criteria = intent_fidelity.get("success_criteria", [])
            if isinstance(criteria, list) and criteria:
                st.markdown("**Success criteria:**")
                for item in criteria:
                    st.markdown(f"- {item}")
            if intent_fidelity.get("drift_risk"):
                st.markdown(f"**Drift risk:** {intent_fidelity['drift_risk']}")

    rows = []
    for layer, payload in data.get("layers", {}).items():
        for step in payload.get("steps", []):
            if not any(key in step for key in ("harness_stage", "artifact_contract", "verifier_gate")):
                continue
            rows.append({
                "layer": layer,
                "stage": step.get("harness_stage", ""),
                "artifact_contract": step.get("artifact_contract", step.get("artifacts", [])),
                "verifier_gate": step.get("verifier_gate", ""),
                "failure_taxonomy": step.get("failure_taxonomy", ""),
            })
    if rows:
        st.markdown("#### Stage Gates")
        st.table(rows)

    evidence = data.get("verification_evidence", [])
    if isinstance(evidence, list) and evidence:
        st.markdown("#### Verification Evidence")
        st.table(evidence)

    payloads = data.get("artifact_payloads", {})
    if isinstance(payloads, dict) and payloads:
        st.markdown("#### Artifact Contract Visualization")
        artifact_rows = [
            {
                "artifact": artifact,
                "contract_evidence": artifact_payload_summary(payloads.get(artifact)),
            }
            for artifact in data.get("artifacts", [])
            if artifact in payloads
        ]
        if artifact_rows:
            st.table(artifact_rows)
        for artifact in data.get("artifacts", []):
            payload = payloads.get(artifact)
            if payload is None:
                continue
            with st.expander(f"Artifact: {artifact}"):
                if isinstance(payload, dict) and payload.get("type") == "text":
                    st.code(payload.get("preview", ""), language="text")
                else:
                    st.json(payload)


def main() -> None:
    global st
    import streamlit as st

    st.set_page_config(page_title="Mumei Demo Dashboard", layout="wide")
    st.title("Mumei Secure Verification Demo")
    if st.sidebar.radio("View", ("Scenarios", "Unified Reviewer UX")) == "Unified Reviewer UX":
        if __package__:
            from .unified_reviewer_view import render_view
        else:
            from unified_reviewer_view import render_view

        render_view(st)
        return

    names = scenario_names()
    if not names:
        st.warning("No scenarios found.")
        return

    scenario = st.sidebar.selectbox("Scenario", names)
    result_path = latest_result(scenario)
    if result_path is None:
        st.info("Run the scenario first to generate a report.")
        return

    data = load_json(result_path)
    st.caption(f"Report: `{result_path}`")
    layers = data.get("layers", {})
    has_lean = "l3_lean" in layers
    caption, density_title, density_unit = verification_labels(data)
    st.caption(f"Verification: **{caption}**")
    if "evidence_summary" in data or "external_check_freshness" in data:
        st.markdown(render_evidence(data))

    cols = st.columns(len(layers) or 1)
    for col, (layer, payload) in zip(cols, layers.items()):
        col.metric(layer, payload.get("status", "UNKNOWN"))

    density = data.get("proof_density", {})
    metric_cols = st.columns(5 if has_lean else 4)
    metric_cols[0].metric(
        density_title,
        f"{density.get('percentage', 0):g}%",
        f"{density.get('verified', 0)}/{density.get('total', 0)} {density_unit}",
    )
    metric_cols[1].metric("Harness Contract", compliance_label(data))
    metric_cols[2].metric("Intent Fidelity", intent_fidelity_label(data))
    if has_lean:
        lean_verified, lean_total, lean_percentage = layer_density_values(data, "l3_lean")
        metric_cols[3].metric(
            "Lean Proof Coverage",
            f"{lean_percentage:g}%" if lean_total else "N/A",
            f"{lean_verified}/{lean_total} Lean steps",
        )
    metric_cols[4 if has_lean else 3].metric("Claim Book", claim_book_label(data))

    render_spec_code_mapping(data)
    render_harness_contract(data)

    st.subheader("Step Details")
    report_dir = result_path.parent
    for layer, payload in data.get("layers", {}).items():
        st.markdown(f"### {layer}")
        for step in payload.get("steps", []):
            label = f"{step.get('display_status', step.get('status'))}: {step.get('name')}"
            with st.expander(label):
                st.json({k: v for k, v in step.items() if k not in {"stdout", "stderr"}})
                log_path = report_dir / step.get("output_file", "")
                if log_path.exists():
                    st.code(log_path.read_text(encoding="utf-8"), language="text")
                elif step.get("stdout") or step.get("stderr"):
                    st.code(f"{step.get('stdout', '')}\n{step.get('stderr', '')}", language="text")

    st.subheader("Proof Certificates")
    artifacts = data.get("artifacts", [])
    excluded = external_claim_artifacts(data.get("external_check"), report_dir, artifacts)
    for artifact in artifacts:
        if artifact not in excluded and artifact.endswith((".proof.json", ".lean-cert.json")):
            path = report_dir / artifact
            if path.exists():
                with st.expander(artifact):
                    st.json(load_json(path))

    density_items = []
    for name in names:
        path = latest_result(name)
        if not path:
            continue
        density_items.append((name, load_json(path)))
    proof_rows, route_rows = cross_scenario_density_rows(density_items)
    if proof_rows:
        st.subheader("Cross-scenario Proof Density")
        st.bar_chart(proof_rows, x="scenario", y="density")
    if route_rows:
        st.subheader("Cross-scenario Bounded Route Steps (not Z3/Lean proofs)")
        st.bar_chart(route_rows, x="scenario", y="density")

    lean_chart_rows = []
    for name in names:
        path = latest_result(name)
        if not path:
            continue
        item = load_json(path)
        if "l3_lean" not in item.get("layers", {}):
            continue
        lean_verified, lean_total, lean_percentage = layer_density_values(item, "l3_lean")
        if lean_total == 0:
            continue
        lean_chart_rows.append({
            "scenario": name,
            "density": lean_percentage,
            "verified": lean_verified,
            "total": lean_total,
        })
    if lean_chart_rows:
        st.subheader("Cross-scenario Lean Proof Coverage")
        st.bar_chart(lean_chart_rows, x="scenario", y="density")


if __name__ == "__main__":
    main()
