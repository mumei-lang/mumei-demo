"""Iteration-2 measurement executor — producer-side machinery.

Executes a frozen v2 evaluation plan against pinned candidate artifacts and
reference ports, producing cohort measurement reports (v1), evaluator
artifacts, and a measurement manifest (v0). Session start is the executor's
first action: every input read is measurement-phase. Nothing is read before
the session starts; pre_measurement entries never legitimately appear in
executor-produced logs.

Fail-closed operational semantics:
- binary digest mismatch before any execution → measurement incomplete, no
  invalidation record (no outcomes were ever generated)
- digest mismatch in pinned artifacts detected mid-measurement → invalidation
  trigger, measurement abort, invalidation record issued, no completion manifest
- aborted cohorts never produce partial reports
- executor never computes verdicts by hand: classifications are mechanical
  applications of the frozen decision table, transcribed with their inputs so
  consumers can re-apply independently

This module never fabricates real measurement evidence: synthetic rehearsal
runs are explicitly marked synthetic in every report.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evidence_containment as ec  # noqa: E402
import evaluate_baseline_witness_retention as retention_eval  # noqa: E402
import replay_requires_witness as replay_eval  # noqa: E402
import validate_iteration2_measurement_manifests as mm  # noqa: E402
import validate_iteration2_v2_schemas as v2  # noqa: E402
from measure_replacement_recheck import check_compatibility, substitute_contract, substitution_preserves_invariants  # noqa: E402
from mumei_verify import verify_text  # noqa: E402

VERIFY_TIMEOUT = 120

# deterministic artifact reference scheme — pinned in docs/analysis, must match
# bundle packaging. Candidate references come verbatim from the candidate
# manifest entries; generated artifacts use this scheme.
GENERATED_REFERENCE_SCHEMES = {
    "vacuity": "artifact://iteration2/vacuity/{id}/run{run}",
    "retention": "artifact://iteration2/retention/{id}/run{run}",
    "row_evidence": "artifact://iteration2/row-evidence/{id}/run{run}",
}
EVALUATOR_IDENTITY = "evaluate_baseline_witness_retention.py@v0"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def cohort_key_id(key: dict) -> str:
    return f"{key['id']}/run{key['run']}"


CANDIDATE_V1_KEYS = {"schema_version", "atom", "params", "types", "struct_defs", "requires", "ensures", "provenance", "policy_id"}
CANDIDATE_V1_SCHEMA = "mumei-demo.iteration2-candidate/v1"


def validate_candidate_shape(candidate: object) -> list[str]:
    """Fail-closed structural validation of a candidate artifact against the
    iteration2-candidate/v1 shape. Malformed candidates are never measured."""
    problems: list[str] = []
    if not isinstance(candidate, dict):
        return ["candidate: expected object"]
    keys = set(candidate)
    missing = CANDIDATE_V1_KEYS - keys
    extra = keys - CANDIDATE_V1_KEYS
    if missing:
        problems.append(f"candidate: missing keys {sorted(missing)}")
    if extra:
        problems.append(f"candidate: extra keys {sorted(extra)}")
    if problems:
        return problems
    if candidate.get("schema_version") != CANDIDATE_V1_SCHEMA:
        problems.append("candidate.schema_version: unknown schema")
    if not isinstance(candidate.get("atom"), str) or not candidate["atom"]:
        problems.append("candidate.atom: required non-empty string")
    params = candidate.get("params")
    if not isinstance(params, list) or any(
        not isinstance(p, dict) or set(p) != {"name", "type"} or not isinstance(p["name"], str) or not isinstance(p["type"], str)
        for p in params
    ):
        problems.append("candidate.params: expected array of {name,type} objects")
    types = candidate.get("types")
    if not isinstance(types, dict) or any(not isinstance(k, str) or not isinstance(v, str) for k, v in types.items()):
        problems.append("candidate.types: expected string→string object")
    if not isinstance(candidate.get("struct_defs"), list):
        problems.append("candidate.struct_defs: expected array")
    if not isinstance(candidate.get("requires"), str):
        problems.append("candidate.requires: expected string")
    if not isinstance(candidate.get("ensures"), str):
        problems.append("candidate.ensures: expected string")
    if not isinstance(candidate.get("provenance"), dict):
        problems.append("candidate.provenance: expected object")
    if not isinstance(candidate.get("policy_id"), str) or not candidate["policy_id"]:
        problems.append("candidate.policy_id: required non-empty string")
    return problems


def port_pins_for(iteration1: dict, id_run: str) -> dict | None:
    ports = ((iteration1.get("pins") or {}).get("ports") or {})
    pin = ports.get(id_run)
    return pin if isinstance(pin, dict) else None


def resolve_artifact_reference(root: Path, reference: str) -> Path | None:
    """Location-addressed artifact resolution: artifact://<relative-path> maps
    to <root>/<relative-path>. Bytes are digest-verified at measurement time;
    a mismatch mid-measurement is an invalidation trigger, not a silent skip."""
    if not isinstance(reference, str) or not reference.startswith("artifact://"):
        return None
    relative = reference[len("artifact://"):]
    if not relative or relative.startswith("/") or ".." in relative.split("/"):
        return None
    return root / relative


class MeasurementAbort(Exception):
    """Invalidation trigger fired mid-measurement — abort everything."""

    def __init__(self, trigger_verbatim: str, evidence_reference: dict, reason: str, detected_in_cohort: str | None = None):
        super().__init__(reason)
        self.trigger_verbatim = trigger_verbatim
        self.evidence_reference = evidence_reference
        self.reason = reason
        self.detected_in_cohort = detected_in_cohort


class MeasurementIncomplete(Exception):
    """Pre-outcome validation failure — no record, no manifest, no evidence."""


class AccessLog:
    """Measurement-phase access log. All entries are measurement phase by
    construction — the session-start-first protocol means nothing is read
    before it. Entries cover evidence-bearing artifact references only:
    input reads and output artifact writes are recorded identically."""

    def __init__(self, script_identity: str):
        self.script_identity = script_identity
        self.entries: list[dict] = []

    def record(self, reference: str, artifact_sha256: str, cohort_scope: str) -> None:
        self.entries.append({
            "script_identity": self.script_identity,
            "artifact_reference": reference,
            "artifact_sha256": artifact_sha256,
            "cohort_scope": cohort_scope,
            "access_phase": "measurement",
        })


def load_json_bytes(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    return json.loads(data.decode("utf-8")), data


def validate_binary_executor(binary: Path, plan: dict) -> list[str]:
    """Measure the pinned binary bytes and compare against the frozen plan pin.
    Runs after input reads but before ANY binary execution — mismatch means the
    binary never executes."""
    problems: list[str] = []
    executor = plan.get("measurement_executor") or {}
    if executor.get("mode") != "pinned_binary":
        return ["plan measurement_executor is not pinned_binary — real measurement requires a pinned executor"]
    if not binary.is_file():
        return [f"pinned binary {binary} missing"]
    actual = sha256_file(binary)
    if actual != executor.get("binary_sha256"):
        problems.append(
            f"binary digest mismatch: pinned {executor.get('binary_sha256')[:16]}… but file measures {actual[:16]}… — "
            "binary never executes, measurement incomplete"
        )
    return problems


def validate_inputs(plan: dict, plan_path: Path, manifest_doc: dict, manifest_bytes: bytes, iteration1: dict, iteration1_bytes: bytes) -> list[str]:
    """Schema/digest validation of all pinned inputs before any outcome generation."""
    problems: list[str] = []
    plan_problems = v2.validate_plan_v2(plan)
    if plan_problems:
        problems.append(f"frozen plan schema-invalid: {plan_problems[0]}")
    if plan.get("plan_digest") != v2.plan_digest(plan):
        problems.append("embedded plan_digest does not match canonical digest")

    generation = plan.get("candidate_generation") or {}
    candidate_pin = generation.get("candidate_bytes") or {}
    if sha256_bytes(manifest_bytes) != candidate_pin.get("manifest_digest"):
        problems.append("candidate manifest raw digest mismatch against frozen plan pin")
    if len(manifest_bytes) != candidate_pin.get("byte_count"):
        problems.append("candidate manifest byte_count mismatch against frozen plan pin")

    if iteration1.get("schema") != "mumei-demo.replacement-implementation-recheck/v0":
        problems.append("iteration-1 artifact schema mismatch")
    if not isinstance(iteration1.get("rows"), list):
        problems.append("iteration-1 artifact rows missing")

    # all-cohort baseline binding preflight: every cohort must bind consistently
    # to the same input artifact — schema exact, digest matching the actual input
    # bytes, row_mapping covering exactly the cohort keys with canonical row
    # references. Contradictory references across cohorts are never reconciled;
    # stale digests in any cohort fail closed.
    expected_schema = "mumei-demo.replacement-implementation-recheck/v0"
    actual_digest = sha256_bytes(iteration1_bytes)
    seen_references: set = set()
    for cohort_name in v2.COHORT_NAMES:
        cohort = (plan.get("cohorts") or {}).get(cohort_name) or {}
        keys = {f"{item['id']}/run{item['run']}" for item in cohort.get("keys") or [] if isinstance(item, dict)}
        binding = cohort.get("baseline_labels_binding") or {}
        bpath = f"cohorts.{cohort_name}.baseline_labels_binding"
        if binding.get("artifact_schema") != expected_schema:
            problems.append(f"{bpath}.artifact_schema: must exactly be {expected_schema}")
        reference = binding.get("artifact_reference")
        if isinstance(reference, str) and reference:
            seen_references.add(reference)
        else:
            problems.append(f"{bpath}.artifact_reference: required")
        if binding.get("sha256") != actual_digest:
            problems.append(f"{bpath}.sha256: digest does not match the actual iteration-1 input bytes — stale or foreign binding")
        mapping = binding.get("row_mapping") or {}
        if set(mapping) != keys:
            problems.append(f"{bpath}.row_mapping: must map exactly the cohort keys")
        else:
            for rendered, target in mapping.items():
                cid, _, runpart = rendered.partition("/run")
                canonical = f"rows[id={cid},run={runpart}]"
                if target != canonical:
                    problems.append(f"{bpath}.row_mapping[{rendered}]: must be the canonical row reference {canonical}")
                    break
    if len(seen_references) > 1:
        problems.append(f"baseline bindings disagree across cohorts — references {sorted(seen_references)} must be a single consistent input artifact")
    _ = plan_path
    _ = manifest_doc
    return problems


def find_port_dirs(ports_root: Path) -> dict[str, Path]:
    """case-id → directory containing substitutable buggy.mm/fixed.mm pair."""
    ports: dict[str, Path] = {}
    if not ports_root.is_dir():
        return ports
    for fixed in sorted(ports_root.rglob("fixed.mm")):
        buggy = fixed.with_name("buggy.mm")
        if buggy.is_file():
            ports[fixed.parent.name] = fixed.parent
    return ports


def verify_outcome_or_failure(result: dict) -> tuple[str, str | None]:
    """Map verify_text output to the v1 outcome vocabulary + operational failure."""
    if result.get("failure_kind") in ("environment_failure", "budget_exhausted"):
        return "unknown", f"verifier operational failure: {result.get('status')}"
    return result["outcome"], None


def measure_row(
    key: dict,
    candidate: dict,
    candidate_reference: str,
    candidate_sha256: str,
    plan: dict,
    port_dir: Path,
    witness_root: Path,
    mumei_bin: str,
    output_dir: Path,
    access_log: AccessLog,
    plan_digest_value: str,
) -> dict:
    """Execute one cohort row. Never raises for row-level failure — failures
    become operational_failure/not_established rows. Invalidation triggers
    raise MeasurementAbort."""
    cid, run = key["id"], key["run"]
    row_key = cohort_key_id(key)
    scope = "all"

    rendered = {}
    substitution_problem = None
    for variant in ("buggy", "fixed"):
        text = (port_dir / f"{variant}.mm").read_text(encoding="utf-8")
        out = substitute_contract(text, candidate.get("atom"), candidate.get("requires", ""), candidate.get("ensures", ""))
        if out is None:
            substitution_problem = f"contract substitution failed for {variant} — header structure unparsable"
            break
        rendered_text, _header = out
        if not substitution_preserves_invariants(text, rendered_text):
            substitution_problem = f"substitution altered bytes outside requires/ensures for {variant}"
            break
        rendered[variant] = rendered_text

    vacuity_artifact = replay_eval.evaluate_replay_witness(candidate, mumei_bin, plan_digest=plan_digest_value)
    vacuity_bytes = json.dumps(vacuity_artifact, sort_keys=True).encode()
    vacuity_ref = GENERATED_REFERENCE_SCHEMES["vacuity"].format(id=cid, run=run)
    vacuity_path = output_dir / f"vacuity_{cid}_run{run}.json"
    ec.atomic_write_bytes(vacuity_path, vacuity_bytes)
    vacuity_digest = sha256_bytes(vacuity_bytes)
    access_log.record(vacuity_ref, vacuity_digest, scope)

    params = [p["name"] for p in candidate.get("params") or []]
    types = candidate.get("types") or {}
    retention_artifact = retention_eval.evaluate_retention(
        candidate.get("requires", ""), params, types, cid, witness_root
    )
    retention_bytes = json.dumps(retention_artifact, sort_keys=True).encode()
    retention_ref = GENERATED_REFERENCE_SCHEMES["retention"].format(id=cid, run=run)
    retention_path = output_dir / f"retention_{cid}_run{run}.json"
    ec.atomic_write_bytes(retention_path, retention_bytes)
    retention_digest = sha256_bytes(retention_bytes)
    access_log.record(retention_ref, retention_digest, scope)

    operational_failure = None
    post_buggy = "unknown"
    post_fixed = "unknown"
    buggy_raw: dict = {}
    fixed_raw: dict = {}
    if substitution_problem is not None:
        operational_failure = substitution_problem
    else:
        buggy_result = verify_text(mumei_bin, rendered["buggy"], VERIFY_TIMEOUT)
        fixed_result = verify_text(mumei_bin, rendered["fixed"], VERIFY_TIMEOUT)
        buggy_raw = {k: v for k, v in buggy_result.items() if k != "seconds"}
        fixed_raw = {k: v for k, v in fixed_result.items() if k != "seconds"}
        post_buggy, failure = verify_outcome_or_failure(buggy_result)
        if failure:
            operational_failure = f"buggy {failure}"
        post_fixed, failure = verify_outcome_or_failure(fixed_result)
        if failure and operational_failure is None:
            operational_failure = f"fixed {failure}"

    row_evidence = {
        "schema": "mumei-demo.iteration2-row-evidence/v0",
        "cohort_key": {"id": cid, "run": run},
        "source_buggy_mm_sha256": sha256_bytes((port_dir / "buggy.mm").read_bytes()),
        "source_fixed_mm_sha256": sha256_bytes((port_dir / "fixed.mm").read_bytes()),
        "rendered_buggy_sha256": sha256_bytes(rendered["buggy"].encode()) if "buggy" in rendered else None,
        "rendered_fixed_sha256": sha256_bytes(rendered["fixed"].encode()) if "fixed" in rendered else None,
        "buggy_verify_raw": buggy_raw,
        "fixed_verify_raw": fixed_raw,
        "boundary": "executor-generated row evidence — raw verifier output and substitution digests only, never a verdict",
    }
    evidence_bytes = json.dumps(row_evidence, sort_keys=True).encode()
    evidence_ref = GENERATED_REFERENCE_SCHEMES["row_evidence"].format(id=cid, run=run)
    evidence_path = output_dir / f"row_evidence_{cid}_run{run}.json"
    ec.atomic_write_bytes(evidence_path, evidence_bytes)
    evidence_digest = sha256_bytes(evidence_bytes)
    access_log.record(evidence_ref, evidence_digest, scope)

    cohort = None
    for name, body in (plan.get("cohorts") or {}).items():
        if any(isinstance(item, dict) and item.get("id") == cid and item.get("run") == run for item in body.get("keys", [])):
            cohort = body
            break
    label = ((cohort or {}).get("baseline_labels") or {}).get(row_key) or {}
    row_mapping = ((cohort or {}).get("baseline_labels_binding") or {}).get("row_mapping") or {}

    retention_verdict = retention_artifact.get("verdict", "not_established")
    evaluated = retention_verdict in {"retained", "excluded", "unknown", "not_established"}
    row = {
        "cohort_key": {"id": cid, "run": run},
        "baseline_label_reference": {
            "buggy_outcome": label.get("buggy_outcome"),
            "fixed_outcome": label.get("fixed_outcome"),
            "is_false_acceptance": bool(label.get("is_false_acceptance")),
            "is_correct_behavior": bool(label.get("is_correct_behavior")),
            "artifact_row_reference": row_mapping.get(row_key, ""),
        },
        "post_replacement_buggy_outcome": post_buggy,
        "post_replacement_fixed_outcome": post_fixed,
        "operational_failure": operational_failure,
        "vacuity_control_evidence": {
            "verdict": vacuity_artifact.get("verdict", "not_established"),
            "artifact_schema": vacuity_artifact.get("schema"),
            "artifact_digest": vacuity_digest,
            "boundary": vacuity_artifact.get("boundary"),
        },
        "baseline_witness_retention": {
            "verdict": retention_verdict if evaluated else "not_evaluated",
            "evaluator_identity": EVALUATOR_IDENTITY if evaluated else None,
            "artifact_schema": retention_artifact.get("schema") if evaluated else None,
            "artifact_digest": retention_digest if evaluated else None,
            "witness_provenance_classification": retention_artifact.get("witness_provenance_classification"),
            "not_evaluated_reason": None if evaluated else "retention artifact verdict outside the evaluated vocabulary",
            "artifact_reason": retention_artifact.get("reason"),
        },
        "classification": None,  # filled by mechanical table application below
        "evidence_artifacts": [
            {"reference": vacuity_ref, "sha256": vacuity_digest},
            {"reference": retention_ref, "sha256": retention_digest},
            {"reference": evidence_ref, "sha256": evidence_digest},
        ],
        "candidate_artifact": {"reference": candidate_reference, "sha256": candidate_sha256},
        # candidate-ID stability design (docs/analysis/2026-12-06-candidate-id-stability-design.md):
        # additive content identity alongside the row key (a corpus position, never a candidate identity)
        "candidate_id": f"cand-{candidate_sha256[:16]}",
    }
    table = (plan.get("classification") or {}).get("decision_table")
    reapplied = v2.reapply_classification(table, row)
    row["classification"] = reapplied if reapplied is not None else "not_established"
    return row


def build_invalidation_record(plan_digest_value: str, abort: MeasurementAbort, cohorts_detected: list[str], actor: str, timestamp: str) -> dict:
    covers_all = sorted(cohorts_detected) == sorted(v2.COHORT_NAMES)
    return {
        "schema_version": mm.INVALIDATION_RECORD_SCHEMA,
        "evaluation_plan_digest": plan_digest_value,
        "trigger_verbatim": abort.trigger_verbatim,
        "trigger_source": "measurement executor observation",
        "trigger_scope": {"cohorts": sorted(cohorts_detected), "entire_measurement": covers_all},
        "invalidation_effect": "entire_measurement",
        "evidence_reference": abort.evidence_reference,
        "actor_identity": actor,
        "declared_timestamp": timestamp,
        "trust_boundary": mm.RECORD_TRUST_BOUNDARY,
        "salvage_performed": False,
    }


def measure(
    plan_path: Path,
    candidate_manifest_path: Path,
    candidate_dir: Path,
    iteration1_path: Path,
    ports_root: Path,
    witness_root: Path,
    mumei_bin: Path,
    output_dir: Path,
    *,
    synthetic: bool,
    actor: str = "measurement-executor",
    timestamp: str = "undeclared",
) -> dict:
    """Run the measurement session. Returns a result summary dict; artifacts
    are written to output_dir. Never raises for operational paths — the result
    discriminates completed/aborted/incomplete."""
    # Output-tree containment: the iteration2 measurement output tree is
    # immutable one-issuance measurement evidence. Lexical binding only —
    # never .resolve() symlink erasure. The root is closed before any write:
    # symlink root/parents and non-directory targets are refused, and a
    # pre-existing non-empty root is an operator conflict (never silently
    # merged or superseded). No incremental writes reach the final tree:
    # every artifact is written strictly write-once into a fresh
    # unpredictable staging sibling, and only a terminal state (completed:
    # reports+manifest, manifest sealed last; aborted: completed-cohort
    # reports+invalidation trigger evidence+invalidation record) is published
    # with one rename. A crash or incomplete session publishes nothing.
    # Scope honestly bounded: one rename per tree — no multi-tree atomicity
    # claimed; an active same-directory racing attacker is out of scope.
    output_dir = Path(os.path.abspath(output_dir))
    root_problem = ec.output_root_problem(output_dir)
    if root_problem:
        return {"status": "incomplete", "reason": f"output root closure refused measurement fail-closed: {root_problem}"}
    if output_dir.exists() and any(output_dir.iterdir()):
        return {"status": "incomplete", "reason": f"output root is not empty: {output_dir} — immutable one-issuance measurement evidence is never merged or superseded; clear it explicitly as an operator decision"}
    access_log = AccessLog("measure_iteration2.py@v0")

    # session start is the first action — everything from here is measurement phase
    plan, _plan_bytes = load_json_bytes(plan_path)
    manifest_doc, manifest_bytes = load_json_bytes(candidate_manifest_path)
    iteration1, iteration1_bytes = load_json_bytes(iteration1_path)

    if not isinstance(plan, dict):
        return {"status": "incomplete", "reason": "plan unparseable"}
    plan_digest_value = v2.plan_digest(plan)

    # binary digest verification before ANY binary execution — input reads happen first, but no binary invocation precedes this check
    binary_problems = validate_binary_executor(mumei_bin, plan)
    if binary_problems:
        return {"status": "incomplete", "reason": binary_problems[0]}

    input_problems = validate_inputs(plan, plan_path, manifest_doc, manifest_bytes, iteration1, iteration1_bytes)
    if input_problems:
        return {"status": "incomplete", "reason": input_problems[0]}

    # witness manifest preflight — a static measurement input shared by every row.
    # an unreadable manifest degrades every row's retention lane silently (round-5
    # incident: invocation error produced 31 rows of not_established with internally
    # inconsistent null reasons). the honest behavior is to refuse measurement at
    # startup: retention evidence is part of the measured contract, never optional.
    try:
        retention_eval.load_manifest(witness_root)
    except retention_eval.NotEstablished as exc:
        return {"status": "incomplete", "reason": f"witness manifest preflight failed — measurement refused fail-closed: {exc}"}

    # candidate coverage: entries for every non-refused cohort key, artifact
    # files present. generation-refused rows are exactly accounted in the frozen
    # plan — they are never measured (no candidate exists) and never silently
    # dropped: coverage validation requires adopted ∪ refused == plan keys.
    entries = {}
    for entry in manifest_doc.get("entries") or []:
        key = entry.get("cohort_key") or {}
        rendered = cohort_key_id(key) if isinstance(key, dict) and "id" in key else None
        if rendered:
            entries[rendered] = entry
    generation = plan.get("candidate_generation") or {}
    refused_rows = generation.get("refused_rows") or []
    refused_set = set(refused_rows)
    ports = find_port_dirs(ports_root)
    rows_to_measure: list[tuple[str, dict]] = []
    plan_keys: set = set()
    for cohort_name in v2.COHORT_NAMES:
        cohort = (plan.get("cohorts") or {}).get(cohort_name) or {}
        for item in cohort.get("keys") or []:
            rendered = cohort_key_id(item)
            plan_keys.add(rendered)
            if rendered in refused_set:
                continue  # exactly accounted refusal — never measured
            if rendered not in entries:
                return {"status": "incomplete", "reason": f"no candidate manifest entry for {rendered}"}
            if item["id"] not in ports:
                return {"status": "incomplete", "reason": f"no reference port for {item['id']}"}
            rows_to_measure.append((cohort_name, item))

    # candidate manifest schema validation: exact keys for adopted rows
    expected_keys = {cohort_key_id(item) for _c, item in rows_to_measure}
    manifest_problems = v2.validate_candidate_manifest(manifest_doc, expected_keys=expected_keys)
    if manifest_problems:
        return {"status": "incomplete", "reason": f"candidate manifest invalid: {manifest_problems[0]}"}

    # refusal-aware exact coverage: a refused key outside the plan row set, or a
    # plan key in neither category, fails closed — never silently reconciled.
    if not refused_set <= plan_keys:
        return {"status": "incomplete", "reason": f"refused_rows outside the plan row set: {sorted(refused_set - plan_keys)}"}
    adopted_set = set(entries)
    if adopted_set & refused_set:
        return {"status": "incomplete", "reason": "rows both adopted and generation-refused — accounting categories must be disjoint"}
    if adopted_set | refused_set != plan_keys:
        return {"status": "incomplete", "reason": "candidate coverage mismatch under refusal-aware exact accounting"}

    # refusals artifact: digest verification against the frozen plan pin — the
    # pinned artifact is the evidence behind the plan's refused_rows accounting.
    refusals_pin = generation.get("refusals")
    if isinstance(refusals_pin, dict) and refusals_pin.get("reference"):
        refusals_path = resolve_artifact_reference(candidate_dir, refusals_pin["reference"])
        if refusals_path is None or not refusals_path.is_file():
            return {"status": "incomplete", "reason": "refusals artifact missing at pinned reference"}
        refusals_bytes = refusals_path.read_bytes()
        if sha256_bytes(refusals_bytes) != refusals_pin.get("sha256"):
            return {"status": "incomplete", "reason": "refusals artifact digest mismatch against frozen plan pin"}
        if len(refusals_bytes) != refusals_pin.get("byte_count"):
            return {"status": "incomplete", "reason": "refusals artifact byte_count mismatch against frozen plan pin"}
        try:
            refusals_doc = json.loads(refusals_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"status": "incomplete", "reason": "refusals artifact unparseable"}
        artifact_keys = set()
        for rentry in refusals_doc.get("entries") or []:
            rkey = rentry.get("cohort_key") or {}
            if isinstance(rkey, dict) and "id" in rkey:
                artifact_keys.add(cohort_key_id(rkey))
        if artifact_keys != refused_set:
            return {"status": "incomplete", "reason": "refusals artifact keys diverge from the frozen plan refused_rows — the accounting binding is broken"}

    # policy document: existence + sha256 verification fail-closed
    generation = plan.get("candidate_generation") or {}
    policy = generation.get("policy_document")
    if isinstance(policy, dict) and policy.get("reference"):
        policy_path = resolve_artifact_reference(candidate_dir, policy["reference"])
        if policy_path is None or not policy_path.is_file():
            return {"status": "incomplete", "reason": "policy document missing at pinned reference"}
        if sha256_file(policy_path) != policy.get("sha256"):
            return {"status": "incomplete", "reason": "policy document digest mismatch against frozen plan pin"}

    # pre-outcome per-row input validation: candidate shape, byte_count, port pin
    # cross-check against iteration-1, atom/params/struct compatibility. Any
    # failure here means inputs never matched the freeze — measurement incomplete.
    prepared: dict[str, tuple[dict, dict, bytes]] = {}
    for _cname, item in rows_to_measure:
        rendered_key = cohort_key_id(item)
        entry = entries[rendered_key]
        candidate_path = resolve_artifact_reference(candidate_dir, entry["artifact_reference"])
        if candidate_path is None or not candidate_path.is_file():
            return {"status": "incomplete", "reason": f"candidate artifact missing for {rendered_key}"}
        candidate_bytes = candidate_path.read_bytes()
        if len(candidate_bytes) != entry.get("byte_count"):
            return {"status": "incomplete", "reason": f"candidate artifact byte_count mismatch for {rendered_key}"}
        try:
            candidate = json.loads(candidate_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {"status": "incomplete", "reason": f"candidate artifact unparseable for {rendered_key}"}
        shape_problems = validate_candidate_shape(candidate)
        if shape_problems:
            return {"status": "incomplete", "reason": f"candidate artifact malformed for {rendered_key}: {shape_problems[0]}"}
        port_dir = ports[item["id"]]
        pin = port_pins_for(iteration1, rendered_key)
        if pin is None:
            return {"status": "incomplete", "reason": f"no iteration-1 port pin for {rendered_key}"}
        buggy_bytes = (port_dir / "buggy.mm").read_bytes()
        fixed_bytes = (port_dir / "fixed.mm").read_bytes()
        if pin.get("buggy_mm_sha256") and sha256_bytes(buggy_bytes) != pin["buggy_mm_sha256"]:
            return {"status": "incomplete", "reason": f"port buggy.mm digest mismatch against iteration-1 pin for {rendered_key}"}
        if pin.get("fixed_mm_sha256") and sha256_bytes(fixed_bytes) != pin["fixed_mm_sha256"]:
            return {"status": "incomplete", "reason": f"port fixed.mm digest mismatch against iteration-1 pin for {rendered_key}"}
        compat = check_compatibility(fixed_bytes.decode("utf-8"), candidate["atom"], candidate.get("params"), candidate.get("struct_defs"))
        if compat:
            return {"status": "incomplete", "reason": f"port compatibility failure for {rendered_key}: {compat[0]}"}
        prepared[rendered_key] = (entry, candidate, candidate_bytes)

    # record input access — measurement phase, evidence-bearing references only
    access_log.record(generation["candidate_bytes"]["manifest_reference"], sha256_bytes(manifest_bytes), "all")
    binding = ((plan.get("cohorts") or {}).get("training") or {}).get("baseline_labels_binding") or {}
    if binding.get("artifact_reference"):
        access_log.record(binding["artifact_reference"], sha256_bytes(iteration1_bytes), "all")
    policy = generation.get("policy_document")
    if isinstance(policy, dict) and policy.get("reference"):
        policy_path = resolve_artifact_reference(candidate_dir, policy["reference"])
        if policy_path is not None and policy_path.is_file():
            access_log.record(policy["reference"], sha256_file(policy_path), "all")

    reports: dict[str, dict] = {}
    cohorts_completed: list[str] = []
    abort_record: dict | None = None
    cohort_row_artifacts: dict[str, list[str]] = {}

    # fresh unpredictable staging sibling: every measurement artifact lands
    # here first; the final output tree sees nothing until terminal publication
    staging = ec.make_staging_dir(output_dir)

    try:
        for cohort_name in v2.COHORT_NAMES:
            cohort_rows = [(c, item) for c, item in rows_to_measure if c == cohort_name]
            if not cohort_rows:
                continue
            cohort_plan_keys = {cohort_key_id(item) for item in ((plan.get("cohorts") or {}).get(cohort_name) or {}).get("keys") or []}
            cohort_refused = sorted(refused_set & cohort_plan_keys)
            rows_out = []
            for _cname, item in cohort_rows:
                rendered = cohort_key_id(item)
                entry, candidate, _validated_bytes = prepared[rendered]
                candidate_path = resolve_artifact_reference(candidate_dir, entry["artifact_reference"])
                candidate_bytes = candidate_path.read_bytes()
                if sha256_bytes(candidate_bytes) != entry.get("sha256"):
                    # pinned artifact digest mismatch — invalidation trigger
                    raise MeasurementAbort(
                        "any digest mismatch in pinned artifacts invalidates the plan",
                        {"reference": entry["artifact_reference"], "sha256": sha256_bytes(candidate_bytes)},
                        f"candidate artifact {rendered} digest mismatch mid-measurement",
                        detected_in_cohort=cohort_name,
                    )
                access_log.record(entry["artifact_reference"], sha256_bytes(candidate_bytes), cohort_name)
                cohort_row_artifacts.setdefault(cohort_name, []).extend([
                    f"vacuity_{item['id']}_run{item['run']}.json",
                    f"retention_{item['id']}_run{item['run']}.json",
                    f"row_evidence_{item['id']}_run{item['run']}.json",
                ])
                row = measure_row(
                    item, candidate, entry["artifact_reference"], entry["sha256"],
                    plan, ports[item["id"]], witness_root, str(mumei_bin), staging,
                    access_log, plan_digest_value,
                )
                rows_out.append(row)
            distinct = len({r["cohort_key"]["id"] for r in rows_out})
            report = {
                "schema_version": "mumei-demo.iteration2-measurement-report/v1",
                "evaluation_plan_digest": plan_digest_value,
                "cohort": cohort_name,
                **({"lane": plan["lane"]} if plan.get("lane") else {}),
                "rows": rows_out,
                "aggregation": {
                    "rows_measured": len(rows_out),
                    "distinct_defects": distinct,
                    "cohort": cohort_name,
                    # generation-refused rows are excluded from every measurement
                    # denominator — never folded into not_established — and exactly
                    # accounted here as their own statistic.
                    "generation_refused": cohort_refused,
                },
                "synthetic": synthetic,
            }
            reports[cohort_name] = report
            cohorts_completed.append(cohort_name)
    except MeasurementAbort as abort:
        evidence_bytes = json.dumps({"reason": abort.reason}, sort_keys=True).encode()
        evidence_path = staging / "invalidation_trigger_evidence.json"
        ec.atomic_write_bytes(evidence_path, evidence_bytes)
        abort.evidence_reference = {
            "reference": "artifact://iteration2/invalidation-trigger-evidence",
            "sha256": sha256_bytes(evidence_bytes),
        }
        detected = [abort.detected_in_cohort] if abort.detected_in_cohort else sorted(cohorts_completed)
        abort_record = build_invalidation_record(
            plan_digest_value, abort, detected, actor, timestamp,
        )
        record_path = output_dir / "invalidation_record.json"
        ec.atomic_write_bytes(staging / "invalidation_record.json", json.dumps(abort_record, sort_keys=True).encode())
        for name, report in reports.items():
            ec.atomic_write_bytes(staging / f"report.{name}.json", json.dumps(report, sort_keys=True).encode())
        # terminal aborted composition, exact: completed-cohort reports plus
        # the row artifacts those reports reference (rows embed
        # evidence_artifacts digest references), plus the invalidation
        # trigger evidence and invalidation record. Row artifacts of any
        # cohort without a completed report — above all the cohort the abort
        # fired in — are orphan measurement bytes referenced by nothing;
        # publishing them would leave unreferenced partial measurement in the
        # evidence root while the invalidation record declares
        # salvage_performed false. They are measurement intermediates inside
        # staging, never evidence: removed before publication, never copied
        # anywhere as evidence.
        for orphan_cohort, artifact_names in cohort_row_artifacts.items():
            if orphan_cohort in cohorts_completed:
                continue
            for artifact_name in artifact_names:
                try:
                    (staging / artifact_name).unlink()
                except FileNotFoundError:
                    pass
        # terminal aborted bundle publication — one rename (rmdir+rename when
        # a pre-existing empty output dir was accepted); no manifest seal
        # exists for an invalidated measurement: completed-cohort reports and
        # the invalidation evidence are the terminal state
        ec.publish_staged_tree(staging, output_dir)
        return {
            "status": "aborted",
            "reason": abort.reason,
            "invalidation_record": str(record_path),
            "reports_preserved": list(reports),
        }

    for name, report in reports.items():
        ec.atomic_write_bytes(staging / f"report.{name}.json", json.dumps(report, sort_keys=True).encode())

    executor = plan["measurement_executor"]
    manifest = {
        "schema_version": mm.MANIFEST_SCHEMA,
        "evaluation_plan_digest": plan_digest_value,
        "executor_identity": {
            "binary_version": executor.get("version"),
            "source_commit": executor.get("source_commit"),
            "binary_sha256": executor.get("binary_sha256"),
            "pin_status": "pinned",
            "pin_declaration": mm.PINNED_PIN_DECLARATION,
        },
        "cohorts_measured": cohorts_completed,
        "artifact_access_log": access_log.entries,
        "invalidation_declaration": {"invalidation_occurred": False, "record_digests": []},
        "completion_declaration": mm.COMPLETION_DECLARATION,
        "actor_identity": actor,
        "declared_timestamp": timestamp,
        "trust_boundary": mm.MANIFEST_TRUST_BOUNDARY,
    }
    manifest_path = output_dir / "measurement_manifest.json"
    # the manifest is the measurement seal over sibling artifacts — written
    # last inside staging, then the terminal completed bundle is published
    # with one rename: the "manifest present, rows partial" state cannot exist
    ec.atomic_write_bytes(staging / "measurement_manifest.json", json.dumps(manifest, sort_keys=True).encode())
    # publication is one atomic rename onto an absent path; when a
    # pre-existing empty output dir was accepted, publication is the
    # rmdir+rename sequence documented in publish_staged_tree — never a
    # destructive overwrite, since the empty directory carries no content
    ec.publish_staged_tree(staging, output_dir)
    return {
        "status": "completed",
        "cohorts_measured": cohorts_completed,
        "reports": sorted(reports),
        "manifest": str(manifest_path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 measurement executor — frozen plan measurement machinery")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--candidate-manifest", type=Path, required=True)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--iteration1-artifact", type=Path, required=True)
    parser.add_argument("--ports-root", type=Path, required=True)
    parser.add_argument("--witness-root", type=Path, required=True)
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--synthetic", action="store_true", help="mark all reports synthetic — rehearsal only, never real evidence")
    parser.add_argument("--actor", default="measurement-executor")
    parser.add_argument("--timestamp", default="undeclared")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = measure(
        args.plan, args.candidate_manifest, args.candidate_dir, args.iteration1_artifact,
        args.ports_root, args.witness_root, args.mumei_bin, args.output_dir,
        synthetic=args.synthetic, actor=args.actor, timestamp=args.timestamp,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return {"completed": 0, "aborted": 1, "incomplete": 2}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
