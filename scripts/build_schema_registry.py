"""schema registry builder — golden path hardening item 1, phase 1 (inventory).

Mechanical inventory: scans producer scripts for `mumei-demo.*` schema string
literals and emits schemas/registry.json per the design in
docs/analysis/2026-12-06-schema-registry-design.md. Pure inventory — no behavior
change. The registry is committed and digest-pinned; regeneration must be
byte-deterministic (sorted output, stable formatting) so CI can fail closed on
drift in phase 2.

Known layout specs are bound by path+digest where a canonical spec document
exists; missing specs are recorded as null. Write mode also refreshes
schemas/layout-spec-manifest.json from the new registry bytes.
"""
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

from evidence_containment import (
    OverwriteConflict,
    SymlinkTargetRefused,
    UntrustedSourceRefused,
    atomic_replace_pair_best_effort,
)

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_SCHEMA = "mumei-demo.schema-registry/v0"
SCHEMA_RE = re.compile(r"mumei-demo\.[a-zA-Z0-9._-]+/v[0-9]+")

# canonical layout specs that exist today — phase 2 authors the rest
KNOWN_LAYOUT_SPECS = {
    "mumei-demo.unified-reviewer-ux/v1": "docs/schemas/unified-reviewer-ux-v1.md",
    "mumei-demo.human-intake-answer-transcript/v0": "docs/schemas/human-intake-family-v0.md",
    "mumei-demo.human-intake-attestation/v1": "docs/schemas/human-intake-family-v0.md",
    "mumei-demo.layout-spec-manifest/v0": "docs/schemas/layout-spec-manifest-v0.md",
    "mumei-demo.release-decision-packet/v0": "docs/schemas/release-decision-family-v0.md",
    "mumei-demo.release-decision-sheet/v0": "docs/schemas/release-decision-family-v0.md",
    "mumei-demo.execution-chain-head/v1": "docs/schemas/execution-chain-head-v1.md",
    "mumei-demo.chain-evidence/v4": "docs/schemas/chain-evidence-v4.md",
    "mumei-demo.chain-evidence-check/v7": "docs/schemas/chain-evidence-check-v7.md",
    "mumei-demo.chain-witness/v1": "docs/schemas/chain-witness-v1.md",
    "mumei-demo.chain-head-publication/v1": "docs/schemas/chain-head-publication-v1.md",
    "mumei-demo.human-decision-command/v0": "docs/schemas/human-decision-command.md",
    "mumei-demo.human-decision-command/v1": "docs/schemas/human-decision-command.md",
    "mumei-demo.human-decision-command/v2": "docs/schemas/human-decision-command.md",
    "mumei-demo.human-decision-packet/v0": "docs/schemas/human-decision-packet-v0.md",
    "mumei-demo.human-decision-ingestion/v0": "docs/schemas/human-decision-ingestion-v0.md",
    "mumei-demo.human-decision-application/v0": "docs/schemas/human-decision-application-v0.md",
    "mumei-demo.formalization-support/v0": "docs/schemas/formalization-support-v0.md",
    "mumei-demo.decision-packet-pack-integration/v0": "docs/schemas/decision-packet-pack-integration-v0.md",
    "mumei-demo.decision-actor-policy/v0": "docs/schemas/decision-actor-policy-v0.md",
    "mumei-demo.decision-refinement-rehearsal/v0": "docs/schemas/decision-refinement-rehearsal-v0.md",
    "mumei-demo.external-decision-event/v0": "docs/schemas/external-decision-event-v0.md",
    "mumei-demo.iteration2-semantic-copy-measurement/v0": "docs/iteration2/semantic_copy_canonical_spec.md",
    "mumei-demo.iteration2-replay-sidecar/v1": "docs/schemas/iteration2-replay-sidecar-v1.md",
    "mumei-demo.iteration2-evaluation-plan/v2": "docs/schemas/iteration2-evaluation-plan-v2.md",
    "mumei-demo.iteration2-measurement-manifest/v0": "docs/schemas/iteration2-measurement-manifest-v0.md",
    "mumei-demo.iteration2-candidate/v1": "docs/schemas/iteration2-candidate-v1.md",
    "mumei-demo.iteration2-candidate-manifest/v0": "docs/schemas/iteration2-candidate-manifest-v0.md",
    "mumei-demo.iteration2-generation-policy/v0": "docs/schemas/iteration2-generation-policy-v0.md",
    "mumei-demo.iteration2-generation-evidence/v0": "docs/schemas/iteration2-generation-evidence-v0.md",
    "mumei-demo.iteration2-generation-refusals/v0": "docs/schemas/iteration2-generation-refusals-v0.md",
    "mumei-demo.iteration2-generation-freeze-handoff/v0": "docs/schemas/iteration2-generation-freeze-handoff-v0.md",
    "mumei-demo.iteration2-measurement-report/v1": "docs/schemas/iteration2-measurement-report-v1.md",
    "mumei-demo.iteration2-row-evidence/v0": "docs/schemas/iteration2-row-evidence-v0.md",
    "mumei-demo.iteration2-classification/v1": "docs/schemas/iteration2-classification-v2.md",
    "mumei-demo.iteration2-classification/v2": "docs/schemas/iteration2-classification-v2.md",
    "mumei-demo.iteration2-candidate-registry/v0": "docs/schemas/iteration2-candidate-registry-v0.md",    "mumei-demo.evidence-completeness-matrix/v0": "docs/schemas/evidence-completeness-matrix-v0.md",
    "mumei-demo.evidence-completeness-matrix/v1": "docs/schemas/evidence-completeness-matrix-v1.md",
    "mumei-demo.evidence-completeness-matrix/v2": "docs/schemas/evidence-completeness-matrix-v2.md",
    "mumei-demo.evidence-regressions/v1": "docs/schemas/evidence-regressions-v1.md",
    "mumei-demo.fixed-alarm-regression/v1": "docs/schemas/fixed-alarm-regression-v1.md",
    "mumei-demo.output-equivalence-coverage/v1": "docs/schemas/output-equivalence-coverage-v1.md",
    "mumei-demo.record-checks/v1": "docs/schemas/record-checks-v1.md",
    "mumei-demo.evidence-trust-report/v1": "docs/schemas/evidence-trust-report-v1.md",
    "mumei-demo.fixed-alarm-budget/v2": "docs/schemas/fixed-alarm-budget-v2.md",
    "mumei-demo.reference-verification/v1": "docs/schemas/reference-verification-v1.md",
    "mumei-demo.ci-evidence-pack/v2": "docs/schemas/ci-evidence-pack-v2.md",
    "mumei-demo.port-fidelity-gate/v18": "docs/schemas/port-fidelity-gate-v18.md",
    "mumei-demo.contract-fidelity-gate/v1": "docs/schemas/contract-fidelity-gate-v1.md",
    "mumei-demo.sigsum-witness/v1": "docs/schemas/sigsum-witness-v1.md",
    "mumei-demo.contract-bench-preregistration/v1": "docs/schemas/contract-bench-preregistration-v1.md",
    "mumei-demo.contract-bench-prereg-amendment/v1": "docs/schemas/contract-bench-preregistration-v1.md",
    "mumei-demo.contract-bench-prereg-freeze-receipt/v1": "docs/schemas/contract-bench-preregistration-v1.md",
    "mumei-demo.contract-bench-execution-binding/v1": "docs/schemas/contract-bench-preregistration-v1.md",
    "mumei-demo.tsa-witness/v1": "docs/schemas/tsa-witness-v1.md",
    "mumei-demo.sigsum-monitor/v1": "docs/schemas/sigsum-monitor-v1.md",
    "mumei-demo.sigsum-policy/v1": "docs/schemas/sigsum-policy-v1.md",
    "mumei-demo.migration-readiness/v0": "docs/schemas/migration-readiness-v0.md",
    "mumei-demo.migration-decision-record/v0": "docs/schemas/migration-decision-record-v0.md",
    "mumei-demo.migration-recommendation-gate/v0": "docs/schemas/migration-recommendation-gate-v0.md",
    "mumei-demo.guarddrop-validation-decision/v0": "docs/schemas/guarddrop-validation-decision-v0.md",
    "mumei-demo.guarddrop-audit-input/v0": "docs/schemas/guarddrop-family-v0.md",
    "mumei-demo.guarddrop-equivalence-audit/v0": "docs/schemas/guarddrop-family-v0.md",
    "mumei-demo.guarddrop-full-cohort-measurement/v0": "docs/schemas/guarddrop-family-v0.md",
    "mumei-demo.payment-ledger-golden-path-check/v0": "docs/schemas/golden-path-checks-family-v0.md",
    "mumei-demo.easter3-golden-path-check/v0": "docs/schemas/golden-path-checks-family-v0.md",
    "mumei-demo.ymd2ord-golden-path-check/v0": "docs/schemas/golden-path-checks-family-v0.md",
    "mumei-demo.ymd2ord-consumer-recheck/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-evidence-pack/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-agent-spec-quality/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-mutation-controls/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-r7-formalization-candidate/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-r7-formalization-application/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-r10-formalization-candidate/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.ymd2ord-r10-formalization-application/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.easter3-mutation-controls/v0": "docs/schemas/ymd2ord-evidence-family-v0.md",
    "mumei-demo.requirement-traceability-slice/v0": "docs/schemas/requirement-traceability-slice-v0.md",
    "mumei-demo.replacement-recheck-classification/v1": "docs/schemas/replacement-recheck-family.md",
    "mumei-demo.replacement-recheck-pin/v0": "docs/schemas/replacement-recheck-family.md",
    "mumei-demo.replacement-implementation-recheck/v0": "docs/schemas/replacement-recheck-family.md",
    "mumei-demo.machine-tv-bench/v1": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.machine-tv-run-diff/v1": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.t7c2-cohort-seed/v0": "docs/schemas/t7c2-cohort-family-v0.md",
    "mumei-demo.t7c2-cohort/v0": "docs/schemas/t7c2-cohort-family-v0.md",
    "mumei-demo.reviewer-distribution-package-report/v0": "docs/schemas/reviewer-distribution-packaging-v0.md",
    "mumei-demo.reviewer-distribution-private-inventory/v0": "docs/schemas/reviewer-distribution-packaging-v0.md",
    "mumei-demo.native-boundary-replay/v1": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.lean-dual-check-recheck/v1": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.llm-contract-mutation-survival/v0": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.defect-directed-mutation-sensitivity/v0": "docs/schemas/measurement-machinery-family.md",
    "mumei-demo.negative-domain-mutation-sensitivity/v0": "docs/schemas/negative-domain-mutation-sensitivity-v0.md",
    "mumei-demo.openrouter-preflight/v0": "docs/schemas/openrouter-preflight-v0.md",
    "mumei-demo.oss-positive-control-target-manifest/v0": "docs/schemas/oss-positive-control-target-manifest-v0.md",
    "mumei-demo.oss-positive-control-target-manifest/v1": "docs/schemas/oss-positive-control-target-manifest-v1.md",
    "mumei-demo.lane-c-cache-policy/v0": "docs/schemas/lane-c-cache-policy-v0.md",
    "mumei-demo.lane-c-llm-provenance-binding/v0": "docs/schemas/lane-c-llm-provenance-binding-v0.md",
    "mumei-demo.lane-c-llm-provenance-binding/v1": "docs/schemas/lane-c-llm-provenance-binding-v1.md",
    "mumei-demo.prompt-round3-run/v0": "docs/schemas/prompt-round3-run-v0.md",
    "mumei-demo.prompt-round3-analysis/v0": "docs/schemas/prompt-round3-analysis-v0.md",
    "mumei-demo.prompt-round2-antecedent-vacuity-reconstruction-manifest/v0": "docs/schemas/prompt-round2-antecedent-vacuity-reconstruction-v0.md",
    "mumei-demo.track-a-oss-corpus-manifest/v0": "docs/schemas/track-a-corpus-manifest-v0.md",
    "mumei-demo.track-a-oss-adjudication-manifest/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.track-a-oss-blinded-packet/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.track-a-oss-answer-key/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.track-a-oss-blinded-verdicts/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.track-a-oss-finding-adjudications/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.track-a-oss-adjudication-score/v0": "docs/schemas/track-a-adjudication-family-v0.md",
    "mumei-demo.replay-witness-evaluation/v0": "docs/schemas/iteration2-machinery-family.md",
    "mumei-demo.replay-witness-evaluation/v1": "docs/schemas/iteration2-machinery-family.md",
    "mumei-demo.iteration2-candidate-admission/v1": "docs/schemas/iteration2-machinery-family.md",
    "mumei-demo.iteration2-round7-corpus-authoring/v0": "docs/schemas/iteration2-machinery-family.md",
    "mumei-demo.migration-trust-report/v0": "docs/schemas/migration-family-d7.md",
    "mumei-demo.migration-review-queue/v0": "docs/schemas/migration-family-d7.md",
    "mumei-demo.migration-plan/v1": "docs/schemas/migration-family-d7.md",
    "mumei-demo.payment-readiness/v0": "docs/schemas/migration-family-d7.md",
    "mumei-demo.intent-traceability/v0": "docs/schemas/migration-family-d7.md",
    "mumei-demo.intent-fidelity-adversarial/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.intent-fidelity-adversarial-result/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.output-equivalence-policy/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.port-prompt-ablation/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.scenario-evidence/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.independent-model/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.golden-path-live-llm-lane/v0": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.charter-baseline-review/v1": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.schema-registry/v0": "docs/schemas/misc-machinery-family.md",
    "mumei-demo.semantic-gap-control-manifest/v1": "docs/schemas/semantic-gap-controls-family-v1.md",
    "mumei-demo.reviewer-comprehension-rubric/v1": "docs/schemas/semantic-gap-controls-family-v1.md",
    "mumei-demo.semantic-gap-controls/v1": "docs/schemas/semantic-gap-controls-family-v1.md",
    "mumei-demo.three-layer-spec-scenario-fixture/v1": "docs/schemas/three-layer-specification-scenario-v1.md",
    "mumei-demo.three-layer-spec-ideal/v1": "docs/schemas/three-layer-specification-scenario-v1.md",
    "mumei-demo.three-layer-spec-scenario/v1": "docs/schemas/three-layer-specification-scenario-v1.md",
    "mumei-demo.io-behavioral-refinement-spec/v1": "docs/schemas/io-behavioral-refinement-v1.md",
    "mumei-demo.io-behavioral-refinement-report/v1": "docs/schemas/io-behavioral-refinement-v1.md",
    "mumei-demo.verified-kernel-benchmarks/v1": "docs/schemas/verified-kernel-benchmarks-v1.md",

    "mumei-demo.iteration2-copy-tier-measurement/v0": "docs/schemas/iteration2-copy-tier-measurement-v0.md",
    "mumei-demo.iteration2-round6-corpus-authoring/v0": "docs/schemas/iteration2-round6-corpus-authoring-v0.md",
    "mumei-demo.iteration2-invalidation-record/v0": "docs/schemas/iteration2-invalidation-record-v0.md",
    "mumei-demo.baseline-defect-witnesses/v0": "docs/schemas/baseline-defect-witnesses-v0.md",
    "mumei-demo.baseline-witness-retention-evaluation/v0": "docs/schemas/baseline-witness-retention-evaluation-v0.md",
    "mumei-demo.iteration2-evaluation-plan/v1": "docs/schemas/iteration2-evaluation-plan-v2.md",
    "mumei-demo.easter3-evidence-pack/v0": "docs/schemas/lane-evidence-pack-family-v0.md",
    "mumei-demo.payment-ledger-evidence-pack/v0": "docs/schemas/lane-evidence-pack-family-v0.md",
    "mumei-demo.iteration2-replay-sidecar/v0": "docs/schemas/iteration2-replay-sidecar-v0.md",
    "mumei-demo.replay-sidecar-reconstruction/v0": "docs/schemas/replay-sidecar-reconstruction-v0.md",
    "mumei-demo.scored-sheet-evaluation-plan/v0": "docs/schemas/scored-sheet-evaluation-plan-v0.md",
    "mumei-demo.scored-sheet-provenance-verdict/v0": "docs/schemas/scored-sheet-provenance-verdict-v0.md",
}


# Artifact-resident literals: schema strings that live in committed artifact
# bytes (scenario evidence packs, frozen iteration-2 evidence) rather than in
# any producer script, so the script scan cannot discover them. Registration
# is declarative with the owning artifact paths recorded as owners. Discovery
# limitation documented honestly — never silently absent from the inventory.
ARTIFACT_RESIDENT_SCHEMAS = {
    "mumei-demo.oss-positive-control-target-manifest/v0": ["proofs/oss_positive_control_starlette_form_limit/target_manifest.json"],
    "mumei-demo.oss-positive-control-target-manifest/v1": ["proofs/oss_positive_control_werkzeug_multipart_limit/target_manifest.json"],
    "mumei-demo.easter3-evidence-pack/v0": ["scenarios/real_migration_easter3/evidence/pack.json"],
    "mumei-demo.payment-ledger-evidence-pack/v0": ["scenarios/real_migration_payment_ledger/evidence/pack.json"],
    "mumei-demo.iteration2-replay-sidecar/v0": ["evidence/iteration2/round3/replay_sidecar_manifest.json"],
    "mumei-demo.lane-c-cache-policy/v0": [
        "docs/analysis/evidence/lane-c-round5-2026-12-10/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/cache-policy.json",
    ],
    "mumei-demo.prompt-round2-antecedent-vacuity-reconstruction-manifest/v0": ["docs/analysis/evidence/prompt-round2-antecedent-vacuity-reconstruction/reconstruction-manifest.json"],
}


def scan_schemas():
    owners = {}
    for path in sorted((ROOT / "scripts").glob("*.py")):
        text = path.read_text()
        for m in sorted(set(SCHEMA_RE.findall(text))):
            owners.setdefault(m, set()).add(f"scripts/{path.name}")
    for literal, paths in ARTIFACT_RESIDENT_SCHEMAS.items():
        owners.setdefault(literal, set()).update(paths)
    return owners


def build_registry():
    owners = scan_schemas()
    head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip()
    # preserve first-registration commits across regeneration — byte-deterministic
    # output is required for the phase-2 drift gate; only genuinely new entries
    # stamp the current HEAD
    existing = {}
    reg_path = ROOT / "schemas" / "registry.json"
    if reg_path.is_file():
        for e in json.loads(reg_path.read_text()).get("entries", []):
            existing[e["id"]] = e
    entries = []
    for schema_id in sorted(owners):
        prior = existing.get(schema_id, {})
        entry = {
            "id": schema_id,
            "owner": sorted(owners[schema_id]),
            "layout_spec": prior.get("layout_spec"),
            "layout_spec_sha256": prior.get("layout_spec_sha256"),
            "status": prior.get("status", "active"),
            "registered_at_commit": prior.get("registered_at_commit", head),
        }
        spec = KNOWN_LAYOUT_SPECS.get(schema_id)
        if spec is not None and entry["layout_spec"] is None:
            entry["layout_spec"] = spec
        if entry["layout_spec"] is not None:
            spec_bytes = (ROOT / entry["layout_spec"]).read_bytes()
            entry["layout_spec_sha256"] = hashlib.sha256(spec_bytes).hexdigest()
        entries.append(entry)
    return {
        "schema": REGISTRY_SCHEMA,
        "phase": "1 — inventory only, no enforcement; versioning rules verbatim in docs/analysis/2026-12-06-schema-registry-design.md",
        "entries": entries,
    }


def main():
    registry = build_registry()
    out = ROOT / "schemas" / "registry.json"
    payload = json.dumps(registry, indent=1, sort_keys=True) + "\n"
    if "--check" in sys.argv:
        existing = out.read_text() if out.is_file() else None
        if existing != payload:
            print("schema registry drift — run scripts/build_schema_registry.py", file=sys.stderr)
            return 1
        print(f"schema registry current: {len(registry['entries'])} entries")
        return 0
    from build_layout_spec_manifest import MANIFEST_PATH, build_manifest

    registry_bytes = payload.encode("utf-8")
    try:
        manifest = build_manifest(ROOT, registry_bytes=registry_bytes)
        atomic_replace_pair_best_effort(out, registry_bytes, ROOT / MANIFEST_PATH, manifest)
    except (OSError, ValueError, UntrustedSourceRefused, SymlinkTargetRefused, OverwriteConflict) as exc:
        print(f"registry/manifest regeneration rejected: {exc}", file=sys.stderr)
        return 1
    print(f"registry written: {len(registry['entries'])} schema entries, sha256 {hashlib.sha256(registry_bytes).hexdigest()}")
    print(f"layout spec manifest written: {MANIFEST_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
