#!/usr/bin/env python3
"""Regenerate requirement-linked validation artifacts for the real migration lanes.

mumei-demo#521: the lane validation artifacts were generated standalone, so every
atom carries ``traceability.status = not_linked`` even though curated
requirement traceability exists. This script re-measures the *same pinned spec
bytes* with the traceability input that was missing at the original emission, and
writes the result as a NEW additive artifact (``*_reqlinked.json``) next to the
untouched original.

Why additive regeneration is not history rewriting:

- the original artifacts keep their bytes, digests and ``contemporaneous``
  provenance — they remain the historical record of validation state at the
  original emission;
- the reqlinked artifact is explicitly provenanced as a post-hoc regeneration:
  it records when it was produced, which inputs it consumed (by digest), and
  that it re-measures unchanged spec bytes with previously missing input;
- solver/deterministic evidence is freshly recomputed by the same validation
  implementation — nothing is hand-authored, copied or upgraded.

The regeneration never edits specs, never changes approval states, never
suppresses warnings and never chases acceptance rates. Requirement-linked
validation is internal-consistency evidence only.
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

ROOT = Path(__file__).resolve().parents[1]

PROVENANCE_KIND = "regeneration_with_traceability"

# Lane registry: each entry binds the pinned spec, the curated
# traceability input, the untouched original validation artifact and the output
# path for the additive reqlinked artifact.
#
# ymd2ord before-epoch is deliberately absent: the before-spec bytes lived in a
# scratch path (/tmp/ymdwork/ymd2ord_before_reconstruction.mm) that was never
# retained, so the before-epoch validation cannot be honestly re-measured —
# reconstructing spec bytes from the validation artifact's clause text could not
# be byte-verified and would fabricate the input. The before-epoch artifact stays
# not_linked forever; the retention gap is documented in
# docs/analysis/2026-12-04-requirement-linked-validation-regeneration.md.
LANES = (
    {
        "lane": "real_migration_easter3",
        "spec": "mumei/easter3.mm",
        "traceability": "agent_traceability.json",
        "original": "spec_validation_current.json",
        "output": "spec_validation_current_reqlinked.json",
        "pack_artifact_id": "spec_validation_current_reqlinked",
        "pack_metadata_note": (
            "post-hoc regeneration of the contemporaneous validation with "
            "requirement traceability input — internal-consistency "
            "evidence only, never approval or adequacy"
        ),
    },
    {
        "lane": "real_migration_payment_ledger",
        "spec": "mumei/payment_ledger.mm",
        "traceability": "agent_traceability.json",
        "original": "spec_validation_current.json",
        "output": "spec_validation_current_reqlinked.json",
        "pack_artifact_id": "spec_validation_current_reqlinked",
        "pack_metadata_note": (
            "post-hoc regeneration of the contemporaneous validation with "
            "requirement traceability input — internal-consistency "
            "evidence only, never approval or adequacy"
        ),
    },
    {
        "lane": "real_migration_ymd2ord",
        "spec": "mumei/ymd2ord.mm",
        "traceability": "agent_traceability.json",
        "original": "spec_validation_after_epoch_refinement.json",
        "output": "spec_validation_after_epoch_refinement_reqlinked.json",
        "pack_artifact_id": "spec_validation_after_epoch_refinement_reqlinked",
        "pack_metadata_note": (
            "post-hoc regeneration of the after-epoch validation with "
            "requirement traceability input — internal-consistency "
            "evidence only, never approval or adequacy"
        ),
    },
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Regenerate additive requirement-linked validation artifacts "
            "(*_reqlinked.json) for the real migration lanes using the "
            "mumei-agent validation implementation. Originals stay untouched."
        )
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="verify the committed reqlinked artifacts reproduce exactly; write nothing",
    )
    return parser


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _find_agent_repo() -> Path:
    candidates = []
    if os.environ.get("MUMEI_AGENT_REPO"):
        candidates.append(Path(os.environ["MUMEI_AGENT_REPO"]))
    candidates.append(ROOT.parent / "mumei-agent")
    for candidate in candidates:
        if (candidate / "agent" / "spec_validation.py").is_file():
            return candidate
    raise SystemExit(
        "mumei-agent checkout not found — set MUMEI_AGENT_REPO or clone it next to this repo"
    )


def _find_mumei_bin() -> str:
    if os.environ.get("MUMEI_BIN") and Path(os.environ["MUMEI_BIN"]).is_file():
        return os.environ["MUMEI_BIN"]
    for suffix in ("release", "debug"):
        candidate = ROOT.parent / "mumei" / "target" / suffix / "mumei"
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    raise SystemExit("mumei binary not found — set MUMEI_BIN or build the sibling mumei repo")


def _find_agent_python(agent_repo: Path) -> str:
    if os.environ.get("MUMEI_AGENT_PYTHON") and Path(os.environ["MUMEI_AGENT_PYTHON"]).is_file():
        return os.environ["MUMEI_AGENT_PYTHON"]
    venv_python = agent_repo / ".venv" / "bin" / "python"
    if venv_python.is_file():
        return str(venv_python)
    return sys.executable


def _run_validation(
    agent_repo: Path, spec_path: Path, traceability_path: Path, mumei_bin: str
) -> dict:
    """Run the mumei-agent validation implementation — never hand-author statuses."""
    python = _find_agent_python(agent_repo)
    with tempfile.TemporaryDirectory() as tmpdir:
        output = Path(tmpdir) / "out.json"
        result = subprocess.run(
            [
                python,
                "-m",
                "agent",
                "validate-spec-artifact",
                "--spec-file",
                str(spec_path),
                "--traceability-json",
                str(traceability_path),
                "--extraction-provenance",
                "deterministic",
                "--mumei-bin",
                mumei_bin,
                "--output",
                str(output),
            ],
            cwd=str(ROOT),
            env={**os.environ, "PYTHONPATH": str(agent_repo)},
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise SystemExit(
                f"validate-spec-artifact failed for {spec_path}: {result.stderr[-400:]}"
            )
        return json.loads(output.read_text(encoding="utf-8"))


def _apply_provenance(doc: dict, lane_dir: Path, spec_rel: str, original_rel: str, trace_rel: str, trace_kind: str) -> dict:
    """Attach explicit regeneration provenance and stable relative paths.

    The provenance is what makes this additive rather than history rewriting:
    every input is pinned by digest, the regeneration is dated, and the note
    states plainly that the original artifact is the historical record.
    """
    original_path = lane_dir / Path(original_rel).name
    trace_path = lane_dir / Path(trace_rel).name
    spec_path = lane_dir / spec_rel
    # spec_source.path must be a stable repo-relative reference — the original
    # artifacts carry machine-absolute paths, which are not portable evidence.
    doc["spec_source"]["path"] = f"scenarios/{lane_dir.name}/{spec_rel}"
    doc["validation_provenance"] = {
        "kind": PROVENANCE_KIND,
        "generated_by": "scripts/generate_reqlinked_validation.py",
        "note": (
            "post-hoc re-measurement of the unchanged pinned spec bytes with the "
            "traceability input that was missing at the original "
            "emission; solver and deterministic evidence freshly recomputed by the "
            "mumei-agent validation implementation, never hand-authored; the "
            "original artifact remains the historical record of validation state at "
            "the original emission and is byte-identical after this regeneration; "
            "internal-consistency evidence only — not approval, business adequacy, "
            "extraction fidelity, correctness, or semantic equivalence"
        ),
        "inputs": {
            "spec": {
                "path": f"scenarios/{lane_dir.name}/{spec_rel}",
                "sha256": _sha256(spec_path),
            },
            "traceability": {
                "path": f"scenarios/{lane_dir.name}/{trace_rel}",
                "sha256": _sha256(trace_path),
                "kind": trace_kind,
            },
            "original_validation": {
                "path": f"scenarios/{lane_dir.name}/{original_rel}",
                "sha256": _sha256(original_path),
                "note": "untouched historical artifact this regeneration does not replace",
            },
        },
    }
    return doc


def _validate_output(doc: dict, agent_repo: Path) -> list[str]:
    """Self-check through the mumei-agent artifact validator with requirements expected."""
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.spec_validation import validate_spec_validation_artifact

        return validate_spec_validation_artifact(doc, expect_requirements=True)
    finally:
        sys.path.remove(str(agent_repo))


def _update_pack(pack_path: Path, artifact_id: str, artifact_rel: str, digest: str, note: str) -> None:
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    original_id = artifact_id.replace("_reqlinked", "")
    original_entry = next((a for a in pack["artifacts"] if a["id"] == original_id), None)
    if original_entry is None:
        raise SystemExit(f"pack {pack_path} missing original artifact {original_id}")
    entry = {
        "id": artifact_id,
        "path": artifact_rel,
        "sha256": digest,
        "edge_class": "content_identity",
        "producer_classification": "content_identity",
        "producer_metadata_note": note,
    }
    artifacts = [a for a in pack["artifacts"] if a["id"] != artifact_id]
    insert_at = artifacts.index(original_entry) + 1
    artifacts.insert(insert_at, entry)
    pack["artifacts"] = artifacts
    # key order is load-order-preserving on purpose: the pack is a pinned artifact
    # family, so updates must be a minimal byte diff — wholesale reformatting would
    # churn the vendored-copy digests consumers pin and obscure the additive entry
    pack_path.write_text(json.dumps(pack, indent=2) + "\n", encoding="utf-8")


def generate_lane(lane: dict, agent_repo: Path, mumei_bin: str, check: bool) -> list[str]:
    errors: list[str] = []
    lane_dir = ROOT / "scenarios" / lane["lane"]
    spec_path = lane_dir / lane["spec"]
    trace_path = lane_dir / lane["traceability"]
    output_path = lane_dir / lane["output"]
    artifact_rel = f"scenarios/{lane['lane']}/{lane['output']}"

    trace_doc = json.loads(trace_path.read_text(encoding="utf-8"))
    # fail closed on unknown/missing provenance kinds instead of mirroring them
    # into the reqlinked artifact — reuse the canonical mumei-agent validator so
    # human-implying kinds without a review_reference are equally refused.
    # checked before the solver run: a bad input must never produce evidence
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.requirement_traceability import validate_provenance_block

        provenance_problems = validate_provenance_block(trace_doc)
    finally:
        sys.path.remove(str(agent_repo))
    if not isinstance(trace_doc.get("provenance"), dict):
        errors.append(f"{lane['lane']}: traceability provenance missing — regeneration requires explicit honest provenance")
        return errors
    if provenance_problems:
        errors.append(f"{lane['lane']}: traceability provenance invalid — refusing to mirror: {'; '.join(provenance_problems)}")
        return errors
    trace_kind = trace_doc["provenance"]["kind"]
    doc = _run_validation(agent_repo, spec_path, trace_path, mumei_bin)
    doc = _apply_provenance(doc, lane_dir, lane["spec"], lane["original"], lane["traceability"], trace_kind)
    validation_errors = _validate_output(doc, agent_repo)
    if validation_errors:
        errors.extend(f"{lane['lane']}: generated artifact invalid: {e}" for e in validation_errors)
        return errors
    rendered = json.dumps(doc, indent=2, sort_keys=True) + "\n"

    if check:
        if not output_path.is_file():
            errors.append(f"{lane['lane']}: reqlinked artifact missing: {artifact_rel}")
            return errors
        committed = output_path.read_text(encoding="utf-8")
        if committed != rendered:
            errors.append(
                f"{lane['lane']}: committed reqlinked artifact is stale — rerun "
                f"scripts/generate_reqlinked_validation.py"
            )
        return errors

    output_path.write_text(rendered, encoding="utf-8")
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    pack_path = lane_dir / "evidence" / "pack.json"
    _update_pack(pack_path, lane["pack_artifact_id"], artifact_rel, digest, lane["pack_metadata_note"])
    return errors


def main() -> int:
    args = build_parser().parse_args()
    agent_repo = _find_agent_repo()
    mumei_bin = _find_mumei_bin()
    errors: list[str] = []
    for lane in LANES:
        errors.extend(generate_lane(lane, agent_repo, mumei_bin, args.check))
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    mode = "check" if args.check else "generate"
    print(f"requirement-linked validation {mode}: all lanes clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
