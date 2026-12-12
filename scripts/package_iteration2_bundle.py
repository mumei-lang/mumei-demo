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
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evidence_containment as ec  # noqa: E402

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


def validate_producer_revision(producer_merge_commit: str) -> str | None:
    """Fail-closed coherence check for the producer reference pin.

    The bundle pins ``repository: mumei-lang/mumei-demo`` verbatim, so the merge
    commit must be an actual commit of THIS repository — anything else is an
    invocation error (e.g. pinning a producer-artifact merge commit from a
    different repository), and packaging must refuse rather than emit a bundle
    whose producer reference is structurally incoherent.
    """
    if not re.fullmatch(r"[0-9a-f]{40}", producer_merge_commit or ""):
        return "producer merge commit malformed — must be a full lowercase sha1"
    repo_root = Path(__file__).resolve().parent.parent
    try:
        proc = subprocess.run(
            ["git", "cat-file", "-t", producer_merge_commit],
            cwd=repo_root, capture_output=True, text=True, timeout=15,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return f"producer merge commit not verifiable — git unavailable: {exc}"
    if proc.returncode != 0 or proc.stdout.strip() != "commit":
        return (
            "producer merge commit is not a commit of mumei-lang/mumei-demo — "
            "the pinned repository and the commit must be coherent; packaging refuses "
            "rather than issuing a bundle with an incoherent producer reference"
        )
    return None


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
    """Two-phase packaging: gather every byte source and the required reference
    set mechanically, validate completeness fail-closed, then write the bundle.
    An incomplete bundle is never issued — status `incomplete` means no
    PINNED_SOURCE.json exists. Reference-set extraction is structural only:
    access-log references, candidate manifest entries, policy pins, and
    invalidation evidence references are reference-shape data, never outcome
    content."""

    def incomplete(reason: str) -> dict:
        return {"status": "incomplete", "reason": reason}

    revision_problem = validate_producer_revision(producer_merge_commit)
    if revision_problem is not None:
        return incomplete(revision_problem)

    plan_bytes = plan_path.read_bytes()
    plan = json.loads(plan_bytes.decode("utf-8"))

    # phase 1: gather — entries are (role, rel_path, data, reference|None)
    entries: list[tuple[str, str, bytes, str | None]] = []
    problems: list[str] = []

    def add(role: str, rel: str, data: bytes, reference: str | None = None) -> None:
        entries.append((role, rel, data, reference))

    # frozen plan — exactly one
    add("plan", "plan.json", plan_bytes)

    # executor outputs — mechanical name mapping; unrecognized files fail closed
    recognized = set()
    for item in sorted(executor_output.iterdir()) if executor_output.is_dir() else []:
        if not item.is_file():
            continue
        name = item.name
        if re.fullmatch(r"report\.[a-z_]+\.json", name):
            add("report", name, item.read_bytes()); recognized.add(name)
        elif name == "measurement_manifest.json":
            add("measurement_manifest", name, item.read_bytes()); recognized.add(name)
        elif re.fullmatch(r"invalidation_record.*\.json", name):
            add("invalidation_record", name, item.read_bytes()); recognized.add(name)
        elif name == "invalidation_trigger_evidence.json":
            rel = "iteration2/invalidation-trigger-evidence"
            add("artifact", rel, item.read_bytes(), artifact_reference(rel)); recognized.add(name)
        else:
            matched = False
            for prefix, kind in GENERATED_KINDS.items():
                m = re.fullmatch(rf"{prefix}_(.+)_run(\d+)\.json", name)
                if m:
                    rel = f"iteration2/{kind}/{m.group(1)}/run{m.group(2)}"
                    add("artifact", rel, item.read_bytes(), artifact_reference(rel))
                    recognized.add(name)
                    matched = True
                    break
            if not matched and name.endswith(".json"):
                problems.append(f"executor output contains unrecognized file {name!r} — refusing to guess its role")

    # iteration-1 baseline artifact — every distinct binding reference must be
    # packaged; silent collapse of multiple distinct references is prohibited
    binding_refs = set()
    for cohort in (plan.get("cohorts") or {}).values():
        binding = (cohort or {}).get("baseline_labels_binding") or {}
        ref = binding.get("artifact_reference")
        if isinstance(ref, str) and ref:
            binding_refs.add(ref)
    iteration1_bytes = iteration1_path.read_bytes()
    if len(binding_refs) > 1:
        problems.append(f"multiple distinct iteration-1 binding references {sorted(binding_refs)} — refusing to collapse silently")
    elif binding_refs:
        binding_ref = sorted(binding_refs)[0]
        binding_rel = binding_ref[len("artifact://"):] if binding_ref.startswith("artifact://") else "iteration1.json"
        add("artifact", binding_rel, iteration1_bytes, binding_ref)
    else:
        add("artifact", "iteration1.json", iteration1_bytes, artifact_reference("iteration1.json"))

    # candidate manifest + candidate artifacts
    candidate_pin = (plan.get("candidate_generation") or {}).get("candidate_bytes") or {}
    manifest_doc = None
    if candidate_manifest_path is not None and candidate_manifest_path.is_file():
        manifest_bytes = candidate_manifest_path.read_bytes()
        manifest_ref = candidate_pin.get("manifest_reference") or artifact_reference("candidate-manifest")
        manifest_rel = manifest_ref[len("artifact://"):] if manifest_ref.startswith("artifact://") else "candidate-manifest"
        add("artifact", manifest_rel, manifest_bytes, manifest_ref)
        manifest_doc = json.loads(manifest_bytes.decode("utf-8"))
        for entry in manifest_doc.get("entries") or []:
            ref = entry.get("artifact_reference")
            if not isinstance(ref, str) or not ref.startswith("artifact://"):
                problems.append(f"candidate manifest entry reference malformed: {ref!r}")
                continue
            rel = ref[len("artifact://"):]
            source = candidate_dir / rel
            if not source.is_file():
                problems.append(f"candidate artifact bytes missing for {ref}")
                continue
            add("artifact", rel, source.read_bytes(), ref)
    else:
        problems.append("candidate manifest bytes missing — cannot package the candidate chain")

    # policy document
    policy = (plan.get("candidate_generation") or {}).get("policy_document")
    if isinstance(policy, dict) and isinstance(policy.get("reference"), str):
        policy_ref = policy["reference"]
        policy_rel = policy_ref[len("artifact://"):] if policy_ref.startswith("artifact://") else "policy-document"
        policy_path = candidate_dir / policy_rel
        if not policy_path.is_file():
            problems.append(f"policy document bytes missing at {policy_rel}")
        else:
            add("artifact", policy_rel, policy_path.read_bytes(), policy_ref)

    # generation refusals artifact — refusal evidence is first-class bundle
    # content: the digest-pinned record behind the plan's refused_rows accounting.
    refusals_pin = (plan.get("candidate_generation") or {}).get("refusals")
    if isinstance(refusals_pin, dict) and isinstance(refusals_pin.get("reference"), str):
        refusals_ref = refusals_pin["reference"]
        refusals_rel = refusals_ref[len("artifact://"):] if refusals_ref.startswith("artifact://") else "candidates/refusals.json"
        refusals_path = candidate_dir / refusals_rel
        if not refusals_path.is_file():
            problems.append(f"refusals artifact bytes missing at {refusals_rel} — refusal evidence must never be silently absent")
        else:
            refusals_bytes = refusals_path.read_bytes()
            if hashlib.sha256(refusals_bytes).hexdigest() != refusals_pin.get("sha256"):
                problems.append("refusals artifact digest mismatch against the frozen plan pin — refusal evidence tampered")
            else:
                add("artifact", refusals_rel, refusals_bytes, refusals_ref)

    # generation evidence + workspace — workspace paths preserved verbatim at
    # bundle root so workspace_manifest entries cross-check without translation
    if generation_evidence_path is not None and generation_evidence_path.is_file():
        add("artifact", "generation_evidence.json", generation_evidence_path.read_bytes(), artifact_reference("generation_evidence.json"))
    if generation_workspace is not None and generation_workspace.is_dir():
        for workspace_file in sorted(p for p in generation_workspace.rglob("*") if p.is_file()):
            rel = workspace_file.relative_to(generation_workspace).as_posix()
            if workspace_file.name == "evidence.json":
                continue  # workspace copy of the evidence package — the canonical copy is packaged separately
            add("artifact", rel, workspace_file.read_bytes(), artifact_reference(rel))

    # phase 2a: structural validation of the gathered entries
    by_path: dict[str, tuple[str, bytes, str | None]] = {}
    for role, rel, data, reference in entries:
        existing = by_path.get(rel)
        if existing is not None:
            if existing[1] == data and role == "artifact" and existing[0] == "artifact":
                continue  # identical bytes at identical path — dedupe, one entry serves both
            problems.append(f"path collision with differing bytes or roles at {rel!r} — refusing silent namespace rewrite")
            continue
        by_path[rel] = (role, data, reference)

    deduped: list[tuple[str, str, bytes, str | None]] = []
    seen_paths: set[str] = set()
    for role, rel, data, reference in entries:
        if rel in seen_paths:
            continue
        seen_paths.add(rel)
        deduped.append((role, rel, data, reference))

    artifact_by_ref: dict[str, tuple[str, bytes]] = {}
    for role, rel, data, reference in deduped:
        if role == "artifact" and reference:
            if reference in artifact_by_ref:
                problems.append(f"duplicate artifact reference {reference}")
            else:
                artifact_by_ref[reference] = (rel, data)

    # phase 2b: required reference set — mechanically extracted, never outcome data
    required: dict[str, str | None] = {}  # reference → expected sha256 if declared

    def require(ref, digest=None, origin=""):
        if not isinstance(ref, str) or not ref:
            problems.append(f"malformed reference in {origin}")
            return
        if ref in required and digest and required[ref] and required[ref] != digest:
            problems.append(f"conflicting declared digests for {ref} across {origin}")
        required.setdefault(ref, digest)

    # measurement manifest access log references (+ declared digests)
    measurement_manifest_file = executor_output / "measurement_manifest.json"
    if measurement_manifest_file.is_file():
        measurement_manifest_doc = json.loads(measurement_manifest_file.read_bytes().decode("utf-8"))
        for entry in (measurement_manifest_doc.get("artifact_access_log") or []):
            require(entry.get("artifact_reference"), entry.get("artifact_sha256"), "access log")
    # invalidation record evidence references
    for record in sorted(executor_output.glob("invalidation_record*.json")):
        record_doc = json.loads(record.read_bytes().decode("utf-8"))
        ev = record_doc.get("evidence_reference") or {}
        require(ev.get("reference"), ev.get("sha256"), "invalidation record evidence")
    # candidate manifest entry references — existence only. Entry digests are
    # freeze-time pins: in an aborted measurement the divergence between pin and
    # packaged bytes IS the invalidation evidence, never an input inconsistency.
    if manifest_doc is not None:
        for entry in manifest_doc.get("entries") or []:
            require(entry.get("artifact_reference"), None, "candidate manifest")
    # policy pin — digest-checked: policy bytes are generation-time static
    # inputs, and a mismatch means the workspace does not match the freeze
    if isinstance(policy, dict) and isinstance(policy.get("reference"), str):
        require(policy["reference"], policy.get("sha256"), "policy pin")
    # iteration-1 binding references
    for ref in binding_refs:
        require(ref, None, "iteration-1 binding")

    # completeness check: every required reference packaged exactly, digest-consistent
    for ref, declared in sorted(required.items()):
        target = artifact_by_ref.get(ref)
        if target is None:
            problems.append(f"required reference {ref} is not packaged — incomplete bundle prohibited")
        elif declared and sha256_bytes(target[1]) != declared:
            problems.append(f"packaged bytes for {ref} do not match the declared digest — input inconsistency")

    if problems:
        return incomplete(problems[0])

    # phase 3: write — only after completeness is established. The bundle is
    # an immutable one-issuance evidence tree: never silently superseded.
    # Output contract: absent or empty directory only — a non-empty existing
    # output is a conflict requiring explicit operator deletion outside the
    # tool (the legacy unconditional rmtree is removed). Every member path is
    # strictly validated lexically before any write: reference-derived
    # traversal (artifact://../victim or normalized-equivalent spellings) is
    # rejected, never sanitized. The complete tree is built in a fresh
    # unpredictable sibling staging directory — no pre-planted contamination
    # can exist inside it — and published atomically by rename only after the
    # full tree is written, so a failure mid-write never leaves partial
    # evidence at the final path. An active same-directory racing attacker is
    # out of scope; pre-planted contamination is closed.
    output_dir = Path(os.path.abspath(output_dir))
    root_problem = ec.output_root_problem(output_dir)
    if root_problem is not None:
        return {"status": "conflict", "reason": root_problem}
    if output_dir.exists() and any(output_dir.iterdir()):
        return {
            "status": "conflict",
            "reason": f"output root is not empty: {output_dir} — immutable one-issuance evidence is never superseded; delete it explicitly as an operator decision",
        }
    for role, rel, data, reference in deduped:
        rel_problem = ec.strict_relative_path_problem(rel)
        if rel_problem is not None:
            return incomplete(f"bundle member path {rel!r} rejected: {rel_problem} — reference-derived traversal is never written")

    staging = ec.make_staging_dir(output_dir)
    try:
        files: list[dict] = []
        for role, rel, data, reference in deduped:
            dest = staging / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
            entry = {"path": rel, "sha256": sha256_bytes(data), "role": role}
            if role == "artifact":
                entry["reference"] = reference
            files.append(entry)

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
        (staging / "PINNED_SOURCE.json").write_text(json.dumps(pinned, indent=2, sort_keys=True))
        ec.publish_staged_tree(staging, output_dir)
    except BaseException:
        shutil.rmtree(staging, ignore_errors=True)
        raise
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
    return 0 if result.get("status") == "packaged" else 1


if __name__ == "__main__":
    sys.exit(main())
