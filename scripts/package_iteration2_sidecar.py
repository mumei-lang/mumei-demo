#!/usr/bin/env python3
"""iteration-2 replay sidecar packager — one-issuance sidecar emission.

Round-4 packaging machinery: emits the replay sidecar as a single mechanical
issuance — executor binary bytes+pin, pinned z3 runtime shared-library
bytes+pin, per-row port bytes+digests, vacuity control witness raw values,
invocation contract (argv `verify --json case.mm`, loader environment,
timeout, clean temp cwd), executable-bit preservation, and binding to the
final bundle tarball digest — plus a file inventory, a post-upload
reconciliation helper, and a smoke-replay script.

Round-3 lessons implemented verbatim (consumer fail-closed findings):
1. z3 runtime shared-library bytes/digest MUST be bundled — the executor is
   dynamically linked; without libz3.so bytes the runtime closure is open.
2. the invocation contract must declare the loader environment
   (LD_LIBRARY_PATH) — the soname trap: a bin-only path silently falls back
   to the system z3 and outcomes become wrong-but-plausible.
3. the executor file must carry its executable bit through the tarball —
   or the contract must declare the chmod step.
4. binding targets the FINAL bundle tarball digest, never a superseded one.
5. invocation argv order is `verify --json case.mm` — declaration and actual
   invocation must match exactly.
6. vacuity control witness raw values MUST be included — round-3 omitted
   them and the consumer could not independently recompute replay.consistent
   (26/26 rows missing_evidence — design gap, not defect).
7. tarball structure validation (validate_iteration2_bundle_tarball.py) must
   pass on the emitted tarball before upload; post-upload reconciliation
   re-downloads and compares sha256 — never assume transfer fidelity.

Boundary: replay exactness evidence only — never correctness, adequacy,
defect-detection, approval, or semantic-equivalence evidence.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import evidence_containment as ec  # noqa: E402

SCHEMA = "mumei-demo.iteration2-replay-sidecar/v1"  # v1: baseline witness replay_inputs included; the round-3 ad-hoc v2 layout shared the v0 string — a semantic-versioning defect recorded in the round-4 report

INVOCATION_CONTRACT = {
    "argv": ["<executor>", "verify", "--json", "case.mm"],
    "argv_note": "exact argv order — `verify --json case.mm`; the spec file is always named case.mm in a clean temporary cwd; declaration and actual invocation must match exactly (round-3 consumer finding)",
    "timeout_seconds": 120,
    "cwd": "clean temporary directory, empty except case.mm",
    "loader_environment": {
        "LD_LIBRARY_PATH": "<sidecar>/z3-runtime/lib",
        "note": "the executor is dynamically linked against libz3.so.4; the soname resolves ONLY via the pinned runtime directory — pointing LD_LIBRARY_PATH at a bin directory silently falls back to the system z3 and outcomes become wrong-but-plausible. verify z3_version in every JSON output, never assume",
    },
    "output_stability": "producer declaration about the measurement pipeline, not a machine-verified property of the executor",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_sidecar(
    *,
    mumei_bin: Path,
    z3_lib_dir: Path,
    plan_path: Path,
    proofs_root: Path,
    bundle_tarball: Path,
    producer_revision: str,
    output_dir: Path,
    vacuity_dir: Path | None = None,
    refusals_path: Path | None = None,
) -> dict:
    """Gather every byte source mechanically, validate completeness fail-closed,
    write the sidecar tree + tarball + manifest + inventory + smoke replay.

    One-issuance immutable emission: the output root must be absent or empty —
    a non-empty existing output is a conflict requiring explicit operator
    deletion, never silent supersession. All content is built in a fresh
    unpredictable sibling staging directory (no pre-planted contamination can
    exist inside it) and published by atomic rename only after every
    completeness/digest validation and the tarball structural validation
    succeeds — an incomplete issuance leaves no partial evidence at the final
    path. Keys used as path components (cid/run/defect_id) are strictly
    rejected when they carry separators, dot components, or non-normalized
    spellings — byte-compatible for every existing valid key. An active
    same-directory racing attacker is out of scope."""
    problems: list[str] = []

    output_dir = Path(os.path.abspath(output_dir))
    root_problem = ec.output_root_problem(output_dir)
    if root_problem is not None:
        return {"status": "conflict", "reason": root_problem}
    if output_dir.exists() and any(output_dir.iterdir()):
        return {
            "status": "conflict",
            "reason": f"output root is not empty: {output_dir} — one-issuance sidecar evidence is never superseded; delete it explicitly as an operator decision",
        }

    if not mumei_bin.is_file():
        return {"status": "incomplete", "reason": f"executor binary missing: {mumei_bin}"}
    libz3 = z3_lib_dir / "libz3.so"
    if not libz3.is_file():
        return {"status": "incomplete", "reason": f"pinned z3 runtime libz3.so missing: {libz3} — runtime closure cannot be established"}
    if not bundle_tarball.is_file():
        return {"status": "incomplete", "reason": f"final bundle tarball missing: {bundle_tarball} — binding must target the final digest, never a superseded one"}

    plan = json.loads(plan_path.read_bytes())
    plan_digest = sha256_bytes(plan_path.read_bytes())
    bundle_digest = sha256_file(bundle_tarball)

    rows = []
    for cohort_name, cohort in sorted((plan.get("cohorts") or {}).items()):
        for key in (cohort or {}).get("keys") or []:
            rows.append({"id": key["id"], "run": key["run"], "cohort": cohort_name})
    if not rows:
        return {"status": "incomplete", "reason": "frozen plan carries no cohort keys — nothing to package"}
    for row in rows:
        component_problem = ec.path_component_problem(row["id"])
        if component_problem is not None:
            return {"status": "incomplete", "reason": f"cohort key id {row['id']!r} rejected as a path component: {component_problem} — producer-controlled keys are never written as traversal"}
        # run is equally a path carrier: it is embedded verbatim into both the
        # vacuity input read path and the vacuity-witnesses output path, so a
        # separator/dot-carrying run traverses on READ (input artifact lookup)
        # and on WRITE (witness copy) alike. Strict single-component
        # validation before any path derivation — integer-like valid runs are
        # digit strings and pass unchanged (byte-compatible).
        run_problem = ec.path_component_problem(str(row["run"]))
        if run_problem is not None:
            return {"status": "incomplete", "reason": f"cohort key run {row['run']!r} rejected as a path component: {run_problem} — producer-controlled keys are never written as traversal"}

    refused_rows: set[tuple[str, int]] = set()
    if refusals_path is not None:
        refusals_doc = json.loads(refusals_path.read_bytes())
        entries = refusals_doc.get("entries", refusals_doc.get("refusals", refusals_doc.get("rows", [])))
        for entry in entries:
            key = entry.get("cohort_key", entry)
            cid = key.get("id", key.get("defect_id"))
            run = key.get("run")
            if cid is not None and run is not None:
                refused_rows.add((cid, int(run)))

    staging = ec.make_staging_dir(output_dir)
    tree = staging / "sidecar-tree"
    tree.mkdir(parents=True)
    inventory: list[dict] = []

    def place(rel: str, data: bytes, *, executable: bool = False) -> str:
        target = tree / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        if executable:
            target.chmod(target.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        digest = sha256_bytes(data)
        inventory.append({"path": rel, "sha256": digest, "bytes": len(data)})
        return digest

    # executor binary — executable bit preserved through the tarball
    exe_bytes = mumei_bin.read_bytes()
    exe_digest = place("executor/mumei", exe_bytes, executable=True)

    # pinned z3 runtime — every libz3.so* byte object in the directory
    z3_files = sorted(p for p in z3_lib_dir.iterdir() if p.is_file() and p.name.startswith("libz3"))
    if not z3_files:
        return {"status": "incomplete", "reason": f"no libz3.so* byte objects in {z3_lib_dir} — runtime closure cannot be established"}
    z3_pin = {}
    for zf in z3_files:
        d = place(f"z3-runtime/lib/{zf.name}", zf.read_bytes())
        z3_pin[zf.name] = {"sha256": d, "bytes": zf.stat().st_size}

    # baseline witness replay inputs — the pin manifest plus every pinned input
    # file, so the consumer can recompute baseline witness retention independently
    # (round-4 consumer finding: absence regressed coverage vs the round-3 sidecar)
    witness_manifest_path = proofs_root / "replacement_recheck" / "baseline_defect_witnesses.json"
    if not witness_manifest_path.is_file():
        problems.append(f"baseline defect witness pin manifest missing: {witness_manifest_path} — replay input closure cannot be established")
    else:
        wm_bytes = witness_manifest_path.read_bytes()
        place("replay_inputs/baseline_defect_witnesses.json", wm_bytes)
        wm = json.loads(wm_bytes)
        for w in wm.get("witnesses", []):
            rel = w.get("replay_path", "")
            sha = w.get("sha256", "")
            src = proofs_root.parent / rel
            if not src.is_file():
                problems.append(f"replay input missing for {w.get('defect_id')}: {src} — pin manifest references bytes absent from the tree")
                continue
            data = src.read_bytes()
            actual = sha256_bytes(data)
            if sha and actual != sha:
                problems.append(f"replay input digest mismatch for {w.get('defect_id')}: {actual} != pinned {sha} — never package divergent witness bytes")
                continue
            defect_component_problem = ec.path_component_problem(w.get("defect_id"))
            if defect_component_problem is not None:
                problems.append(f"witness defect_id {w.get('defect_id')!r} rejected as a path component: {defect_component_problem}")
                continue
            place(f"replay_inputs/{w.get('defect_id')}/{src.name}", data)

    # per-row port bytes + vacuity control witness raw values
    ports = {}
    for row in rows:
        cid, run = row["id"], row["run"]
        port_dir = None
        for cand in proofs_root.rglob(cid):
            if (cand / "buggy.mm").is_file() and (cand / "fixed.mm").is_file():
                port_dir = cand
                break
        key = f"{cid}/run{run}"
        if port_dir is None:
            problems.append(f"{key}: port directory not found under {proofs_root} — fail closed, never skip")
            continue
        buggy = (port_dir / "buggy.mm").read_bytes()
        fixed = (port_dir / "fixed.mm").read_bytes()
        entry = {
            "defect_id": cid,
            "run": run,
            "cohort": row["cohort"],
            "buggy_mm_sha256": place(f"ports/{cid}/buggy.mm", buggy),
            "fixed_mm_sha256": place(f"ports/{cid}/fixed.mm", fixed),
            "port_path_in_producer_repo": str(port_dir.relative_to(proofs_root.parent)) if port_dir.is_relative_to(proofs_root.parent) else str(port_dir),
            "sidecar_files": {"buggy": f"ports/{cid}/buggy.mm", "fixed": f"ports/{cid}/fixed.mm"},
        }
        # vacuity control witness raw values — mandatory since round-4
        if vacuity_dir is not None:
            vac_path = vacuity_dir / f"vacuity_{cid}_run{run}.json"
            if (cid, run) in refused_rows:
                entry["vacuity_witness_absent_reason"] = "generation_refused — no measurement exists for this row; refusal is a first-class generation outcome recorded in the bundle refusals artifact"
            elif vac_path.is_file():
                vac = json.loads(vac_path.read_bytes())
                raw = vac.get("witness_raw_values")
                if raw is not None:
                    entry["vacuity_control_witness_raw_values"] = raw
                    entry["vacuity_control_witness_sha256"] = vac.get("witness_sha256")
                    witness_bytes = json.dumps({"id": cid, "run": run, "witness_raw_values": raw}, sort_keys=True).encode()
                    place(f"vacuity-witnesses/{cid}_run{run}.json", witness_bytes)
                    entry["sidecar_files"]["vacuity_witness"] = f"vacuity-witnesses/{cid}_run{run}.json"
                elif vac.get("extraction", {}).get("status") == "not_established" and vac.get("extraction", {}).get("reason"):
                    # conditional schema semantics (round-6 consumer finding, canonical): witness extraction
                    # can be honestly impossible (ensures_unsat without requires_witness surface); absence is
                    # first-class evidence when the artifact records the extraction failure verbatim
                    entry["vacuity_witness_absent_reason"] = "extraction_not_established — " + vac["extraction"]["reason"]
                else:
                    problems.append(f"{key}: vacuity artifact lacks witness_raw_values without a recorded extraction failure — round-4 packaging requires them verbatim (round-3 missing_evidence lesson)")
            else:
                problems.append(f"{key}: vacuity artifact missing at {vac_path} — cannot verify witness inclusion")
        ports[key] = entry

    if problems:
        shutil.rmtree(staging, ignore_errors=True)
        return {"status": "incomplete", "reason": "; ".join(problems)}

    manifest = {
        "schema": SCHEMA,
        "purpose": "multi-row exact replay supplement for the evidence bundle — the bundle deliberately does not contain replay closure; this sidecar carries the exact executor binary, pinned z3 runtime, port bytes, vacuity control witness raw values, and invocation contract needed to replay every measured row",
        "boundary": "replay exactness evidence only — never correctness, adequacy, defect-detection, approval, or semantic-equivalence evidence. output stability classification is a producer declaration about the measurement pipeline, not a machine-verified property of the executor",
        "binding": {
            "target_bundle_tarball_sha256": bundle_digest,
            "frozen_plan_digest": plan_digest,
            "producer_machinery_revision": producer_revision,
            "producer_repo": "mumei-lang/mumei-demo",
        },
        "executor": {
            "file": "executor/mumei",
            "sha256": exe_digest,
            "byte_count": len(exe_bytes),
            "executable_bit": "preserved in tarball (mode 0755) — round-3 consumer finding: tar member mode must carry the exec bit or the contract must declare the chmod step",
        },
        "z3_runtime": {
            "directory": "z3-runtime/lib",
            "files": z3_pin,
            "loader_environment": "LD_LIBRARY_PATH=<sidecar>/z3-runtime/lib — soname libz3.so.4 must resolve to these pinned bytes",
        },
        "invocation_contract": INVOCATION_CONTRACT,
        "measured_rows": len(rows),
        "ports": ports,
    }
    manifest_bytes = json.dumps(manifest, indent=2, sort_keys=True).encode() + b"\n"
    place("sidecar_manifest.json", manifest_bytes)

    # smoke replay script — one row, end-to-end invocation-contract check
    smoke = """#!/usr/bin/env bash
# smoke replay: verify one row end-to-end against the invocation contract.
# usage: smoke_replay.sh <sidecar-root> <defect-id>
set -euo pipefail
ROOT="$1"; CID="$2"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
cp "$ROOT/ports/$CID/buggy.mm" "$TMP/case.mm"
cd "$TMP"
LD_LIBRARY_PATH="$ROOT/z3-runtime/lib" timeout 120 "$ROOT/executor/mumei" verify --json case.mm > out.json
python3 -c "
import json, sys
v = json.load(open('out.json'))
assert 'z3_version' in json.dumps(v) or 'outcome' in v, 'output shape unexpected — never assume'
print('smoke replay ok:', v.get('outcome', 'no-outcome-key'), '| z3:', v.get('z3_version', 'unreported'))
"
"""
    place("smoke_replay.sh", smoke.encode(), executable=True)

    # inventory artifact
    inventory_bytes = json.dumps({"schema": SCHEMA + ".inventory", "files": inventory}, indent=2, sort_keys=True).encode() + b"\n"
    (tree / "inventory.json").write_bytes(inventory_bytes)

    # tarball emission — flat root tree, never nested (round-3 packaging defect).
    # Created inside the fresh staging area: no pre-planted symlink victim can
    # be truncated because the staging tree cannot contain planted entries.
    tarball = staging / "it2-replay-sidecar.tar.gz"
    with tarfile.open(tarball, "w:gz") as tar:
        for item in sorted(tree.rglob("*")):
            if item.is_file():
                tar.add(item, arcname=str(item.relative_to(tree)))
    tarball_digest = sha256_file(tarball)

    # structural validation — same invariants as the bundle validator:
    # flat root, no nesting, manifest present, exec bit on executor
    validation_problems = []
    with tarfile.open(tarball, "r:gz") as tar:
        members = tar.getmembers()
        names = [m.name for m in members]
        if any("/it2" in n or n.startswith("it2") for n in names):
            validation_problems.append("nested tree prefix detected — root must be the sidecar tree itself")
        if "sidecar_manifest.json" not in names:
            validation_problems.append("sidecar_manifest.json missing from tarball root")
        exe_members = [m for m in members if m.name == "executor/mumei"]
        if not exe_members:
            validation_problems.append("executor/mumei missing")
        elif not (exe_members[0].mode & 0o111):
            validation_problems.append("executor/mumei lacks executable bit in tarball — round-3 consumer finding")
        if "inventory.json" not in names:
            validation_problems.append("inventory.json missing")
    if validation_problems:
        shutil.rmtree(staging, ignore_errors=True)
        return {"status": "incomplete", "reason": "tarball structure validation failed: " + "; ".join(validation_problems)}

    reconciliation = {
        "schema": SCHEMA + ".reconciliation",
        "sidecar_tarball_sha256": tarball_digest,
        "sidecar_tarball_bytes": tarball.stat().st_size,
        "post_upload_procedure": [
            "re-download the uploaded object and recompute sha256 — compare against sidecar_tarball_sha256 verbatim",
            "gzip -t the downloaded bytes — truncation detection",
            "compare byte_count",
            "ANY mismatch: re-upload, never patch — round-3 transfer defect lesson (uploaded object truncated while tar was still being written)",
        ],
        "file_count": len(inventory) + 1,
    }
    (staging / "reconciliation.json").write_bytes(json.dumps(reconciliation, indent=2, sort_keys=True).encode() + b"\n")

    # publication: the complete validated tree is atomically renamed into the
    # absent/empty output root — an incomplete issuance never leaves partial
    # evidence at the final path.
    final_tarball = output_dir / "it2-replay-sidecar.tar.gz"
    final_manifest = output_dir / "sidecar-tree" / "sidecar_manifest.json"
    ec.publish_staged_tree(staging, output_dir)

    return {
        "status": "complete",
        "sidecar_tarball": str(final_tarball),
        "sidecar_tarball_sha256": tarball_digest,
        "sidecar_tarball_bytes": final_tarball.stat().st_size,
        "manifest": str(final_manifest),
        "inventory_files": len(inventory) + 1,
        "measured_rows": len(rows),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--z3-lib-dir", type=Path, required=True)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--proofs-root", type=Path, required=True)
    parser.add_argument("--bundle-tarball", type=Path, required=True)
    parser.add_argument("--producer-revision", required=True)
    parser.add_argument("--vacuity-dir", type=Path)
    parser.add_argument("--refusals", type=Path, help="path to generation refusals.json — refused rows are annotated instead of requiring vacuity witnesses")
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = build_sidecar(
        mumei_bin=args.mumei_bin,
        z3_lib_dir=args.z3_lib_dir,
        plan_path=args.plan,
        proofs_root=args.proofs_root,
        bundle_tarball=args.bundle_tarball,
        producer_revision=args.producer_revision,
        output_dir=args.output_dir,
        vacuity_dir=args.vacuity_dir,
        refusals_path=args.refusals,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
