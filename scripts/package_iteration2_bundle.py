"""Iteration-2 evidence bundle packaging machinery — producer side.

Collects executor outputs, candidate workspace bytes, and generation evidence
into a consumer-shaped bundle directory and emits `PINNED_SOURCE.json` in the
exact v1 shape the independent consumer re-check expects. The packager is
outcome-blind by construction: it copies bytes, measures digests, and applies
the deterministic reference/path mapping — it never parses report rows, never
reads classifications, and never inspects verifier outcomes. File selection is
mechanical: everything the executor/generator wrote is packaged as-is; the
packager never repairs, completes, or filters content. Aborted-measurement
shapes (no completion manifest, invalidation record present, missing cohort
reports) are packaged exactly as they exist — consumer wholesale demotion is
the consumer's job, not the packager's.

Reference/path convention (pinned in docs/analysis): `artifact://<path>`
references resolve to `<path>` inside the bundle root. Input artifact
references that are not `artifact://`-prefixed (e.g. the iteration-1 binding
reference) are packaged at a deterministic bundle path with the reference
preserved verbatim — consumer resolution is by reference string equality,
never by path shape.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

BUNDLE_SCHEMA = "mumei-audit-consumer-pilot.iteration2-v2-evidence-bundle/v1"

# exact consumer-pinned boundary strings — producer must emit these verbatim.
# changing either string is a schema change on BOTH sides of the boundary.
SYNTHETIC_BUNDLE_BOUNDARY = (
    "explicit synthetic consumer fixture for independent re-check machinery only — never real iteration-2 "
    "candidate cohort, baseline, measurement, resolution, correctness, adequacy, approval, separation, "
    "detection, or semantic-equivalence evidence"
)
REAL_SHAPED_BUNDLE_BOUNDARY = (
    "real-shaped iteration-2 evidence bundle — consumer verifies internal consistency, digest integrity, "
    "schema exactness, and artifact-byte verdict agreement only; producer declarations and semantic properties "
    "remain unverified"
)

GENERATED_KINDS = {
    "vacuity": "vacuity",
    "retention": "retention",
    "row_evidence": "row-evidence",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def copy_into(bundle: Path, rel: str, data: bytes) -> dict:
    dest = bundle / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    return {"path": rel, "sha256": sha256_bytes(data)}


def artifact_reference(rel: str) -> str:
    return f"artifact://{rel}"


def package(
    plan_path: Path,
    executor_output: Path,
    candidate_dir: Path,
    iteration1_path: Path,
    output_dir: Path,
    *,
    candidate_manifest_path: Path | None = None,
    producer_merge_commit: str,
    synthetic: bool,
    generation_workspace: Path | None = None,
    generation_evidence_path: Path | None = None,
    producer_note: str = "iteration-2 evidence bundle packaging",
) -> dict:
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True)

    plan_bytes = plan_path.read_bytes()
    plan = json.loads(plan_bytes.decode("utf-8"))
    files: list[dict] = []

    def add(role: str, rel: str, data: bytes, reference: str | None = None) -> None:
        entry = copy_into(output_dir, rel, data)
        entry["role"] = role
        if role == "artifact":
            entry["reference"] = reference if reference is not None else artifact_reference(rel)
        files.append(entry)

    # frozen plan — exactly one, role plan
    add("plan", "plan.json", plan_bytes)

    # executor outputs — copied wholesale by mechanical name mapping, never parsed
    for report in sorted(executor_output.glob("report.*.json")):
        add("report", report.name, report.read_bytes())
    manifest_file = executor_output / "measurement_manifest.json"
    if manifest_file.is_file():
        add("measurement_manifest", "measurement_manifest.json", manifest_file.read_bytes())
    for record in sorted(executor_output.glob("invalidation_record*.json")):
        add("invalidation_record", record.name, record.read_bytes())
    trigger_evidence = executor_output / "invalidation_trigger_evidence.json"
    if trigger_evidence.is_file():
        rel = "iteration2/invalidation-trigger-evidence"
        add("artifact", rel, trigger_evidence.read_bytes(), artifact_reference(rel))
    for generated in sorted(executor_output.glob("*_*_run*.json")):
        stem = generated.name
        matched = False
        for prefix, kind in GENERATED_KINDS.items():
            m = re.fullmatch(rf"{prefix}_(.+)_run(\d+)\.json", stem)
            if m:
                rel = f"iteration2/{kind}/{m.group(1)}/run{m.group(2)}"
                add("artifact", rel, generated.read_bytes(), artifact_reference(rel))
                matched = True
                break
        _ = matched  # unrecognized generated files are simply not artifacts — they are scratch

    # iteration-1 baseline artifact — reference verbatim from the frozen plan binding
    binding_refs = set()
    for cohort in (plan.get("cohorts") or {}).values():
        binding = (cohort or {}).get("baseline_labels_binding") or {}
        ref = binding.get("artifact_reference")
        if isinstance(ref, str) and ref:
            binding_refs.add(ref)
    iteration1_bytes = iteration1_path.read_bytes()
    for ref in sorted(binding_refs):
        add("artifact", "iteration1.json", iteration1_bytes, ref)
        break  # one artifact entry; identical bytes under multiple refs collapse to the first
    if not binding_refs:
        add("artifact", "iteration1.json", iteration1_bytes, artifact_reference("iteration1.json"))

    # candidate artifacts — authoritative references from the candidate manifest
    candidate_pin = (plan.get("candidate_generation") or {}).get("candidate_bytes") or {}
    if candidate_manifest_path is not None and candidate_manifest_path.is_file():
        manifest_bytes = candidate_manifest_path.read_bytes()
        add("artifact", "candidate-manifest", manifest_bytes, candidate_pin.get("manifest_reference") or artifact_reference("candidate-manifest"))
        manifest_doc = json.loads(manifest_bytes.decode("utf-8"))
        for entry in manifest_doc.get("entries") or []:
            ref = entry.get("artifact_reference")
            if not isinstance(ref, str) or not ref.startswith("artifact://"):
                continue
            rel = ref[len("artifact://"):]
            source = candidate_dir / rel
            if source.is_file():
                add("artifact", rel, source.read_bytes(), ref)
    # manifest bytes absent → package nothing rather than repair; consumer fails closed

    # policy document — reference verbatim from the frozen plan pin
    policy = (plan.get("candidate_generation") or {}).get("policy_document")
    if isinstance(policy, dict) and isinstance(policy.get("reference"), str):
        policy_ref = policy["reference"]
        policy_rel = policy_ref[len("artifact://"):] if policy_ref.startswith("artifact://") else "policy-document"
        policy_path = candidate_dir / policy_rel
        if policy_path.is_file():
            add("artifact", policy_rel, policy_path.read_bytes(), policy_ref)

    # generation evidence package + workspace bytes — paths preserved verbatim
    if generation_evidence_path is not None and generation_evidence_path.is_file():
        evidence_bytes = generation_evidence_path.read_bytes()
        add("artifact", "generation/generation_evidence.json", evidence_bytes, artifact_reference("generation/generation_evidence.json"))
    if generation_workspace is not None and generation_workspace.is_dir():
        for workspace_file in sorted(p for p in generation_workspace.rglob("*") if p.is_file()):
            rel = f"generation/{workspace_file.relative_to(generation_workspace).as_posix()}"
            add("artifact", rel, workspace_file.read_bytes(), artifact_reference(rel))

    pinned = {
        "schema": BUNDLE_SCHEMA,
        "synthetic_fixture": synthetic,
        "boundary": SYNTHETIC_BUNDLE_BOUNDARY if synthetic else REAL_SHAPED_BUNDLE_BOUNDARY,
        "producer_reference": {
            "repository": "mumei-lang/mumei-demo",
            "merge_commit": producer_merge_commit,
            "note": producer_note,
        },
        "files": sorted(files, key=lambda e: e["path"]),
    }
    (output_dir / "PINNED_SOURCE.json").write_text(json.dumps(pinned, indent=2, sort_keys=True))
    return {
        "status": "packaged",
        "bundle": str(output_dir),
        "files": len(files),
        "roles": sorted({e["role"] for e in files}),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="iteration-2 evidence bundle packaging — outcome-blind producer machinery")
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--executor-output", type=Path, required=True)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--iteration1-artifact", type=Path, required=True)
    parser.add_argument("--candidate-manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--producer-merge-commit", required=True)
    parser.add_argument("--synthetic", action="store_true", help="mark the bundle as an explicit synthetic fixture")
    parser.add_argument("--generation-workspace", type=Path)
    parser.add_argument("--generation-evidence", type=Path)
    parser.add_argument("--producer-note", default="iteration-2 evidence bundle packaging")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = package(
        args.plan, args.executor_output, args.candidate_dir, args.iteration1_artifact, args.output_dir,
        candidate_manifest_path=args.candidate_manifest,
        producer_merge_commit=args.producer_merge_commit, synthetic=args.synthetic,
        generation_workspace=args.generation_workspace, generation_evidence_path=args.generation_evidence,
        producer_note=args.producer_note,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
