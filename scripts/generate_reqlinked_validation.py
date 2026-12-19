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
validation is internal-consistency evidence only. Once a later disclosed
formalization application advances live traceability, validation artifacts
pinned by an earlier application are regenerated from that earlier
application's exact after-state bytes, not from the advanced live head; this
keeps historical evidence reproducible without rewriting it.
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

# Supplementary scoped artifact for the importing adjacent-date atom. The
# primary ymd2ord artifact deliberately excludes REQ-R7 once its links point
# at adjacent_epoch_day; this artifact validates exactly that row against the
# matching atom subset, per mumei-agent's subset-validation contract.
R7_ADJACENT = {
    "lane": "real_migration_ymd2ord",
    "spec": "mumei/adjacent_date.mm",
    "traceability": "agent_traceability.json",
    "output": "spec_validation_r7_adjacent_reqlinked.json",
    "pack_artifact_id": "spec_validation_r7_adjacent_reqlinked",
    "after_pack_artifact_id": "spec_validation_after_epoch_refinement_reqlinked",
    "pack_metadata_note": (
        "scoped requirement-linked validation of adjacent_epoch_day for REQ-R7 — "
        "internal-consistency evidence only, never approval, host equivalence, or adequacy"
    ),
}

# Candidate-scoped validation for the unapplied R10 bool-boundary contract.
# This is deliberately not named *_reqlinked.json: REQ-R10 is still live
# unformalized with empty linked_clauses, so treating this artifact as live
# requirement-linked coverage would overclaim the candidate.
R10_BOOL_BOUNDARY = {
    "lane": "real_migration_ymd2ord",
    "spec": "r10_candidate/bool_boundary.mm",
    "proof_certificate": "r10_candidate/bool_boundary.proof.json",
    "candidate": "r10_formalization_candidate.json",
    "output": "spec_validation_r10_bool_boundary_candidate.json",
    "pack_artifact_id": "spec_validation_r10_bool_boundary_candidate",
    "after_pack_artifact_id": "spec_validation_r7_adjacent_reqlinked",
    "pack_metadata_note": (
        "candidate-scoped validation of the unapplied R10 bool-boundary contract — "
        "internal-consistency evidence only, never live linkage, approval, host type-dispatch equivalence, or adequacy"
    ),
    "pack_entry_extra": {
        "adoption_evidence": False,
        "producer_note": (
            "Candidate-scoped validation evidence for the unapplied R10 boundary contract. "
            "It does not apply live row linkage or promotion and is never adoption, approval, "
            "adequacy, host type-dispatch equivalence, or production-acceptance evidence."
        ),
    },
}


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




def _atom_names(spec_path: Path) -> set[str]:
    text = spec_path.read_text(encoding="utf-8")
    return set(re.findall(r"^atom\s+([A-Za-z_][A-Za-z0-9_]*)", text, flags=re.MULTILINE))


def _canonical_json(doc: dict) -> str:
    return json.dumps(doc, indent=2, sort_keys=True) + "\n"


def _ymd2ord_r7_chain_trace_input(lane_dir: Path) -> Path:
    """Return the traceability byte-state that the pinned R7 validation artifacts measure.

    Once the later R10 application exists, live traceability is no longer the
    chain head the historical R7 application validated. The R7 after-bytes are
    the exact input state for those pinned artifacts; using the advanced live
    file would make a byte-stable historical artifact falsely appear stale.
    If the R10 application exists but this byte-state file is absent, returning
    the missing path makes regeneration fail closed rather than silently
    rebinding the historical artifact to the advanced live head.
    """
    r10_application = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization" / "application.json"
    r7_after = ROOT / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization" / "traceability.after.json"
    if r10_application.is_file():
        return r7_after
    return lane_dir / "agent_traceability.json"


def _scoped_traceability(
    trace_doc: dict,
    spec_atoms: set[str],
    *,
    include_requirements: set[str] | None = None,
    coverage_notes: dict[str, str] | None = None,
) -> tuple[dict, dict]:
    """Derive the traceability subset matching one validation input.

    mumei-agent's roll-up contract is explicit: consumers validating an atom
    subset must pass a matching traceability subset. Rows with no linked
    clauses stay visible in the primary artifact; rows linked only to atoms
    outside the input are excluded with a machine-readable reason rather than
    rolling up as false dangling-link invalidity.
    """
    requirements = []
    included_ids = []
    excluded = []
    for req in trace_doc.get("requirements", []):
        req_id = req.get("requirement_id")
        links = req.get("linked_clauses", []) if isinstance(req.get("linked_clauses"), list) else []
        linked_atoms = sorted({link.get("atom") for link in links if isinstance(link, dict) and isinstance(link.get("atom"), str)})
        outside = [atom for atom in linked_atoms if atom not in spec_atoms]
        if include_requirements is not None:
            include = req_id in include_requirements and not outside
            reason = "outside the explicit supplementary validation scope" if req_id not in include_requirements else "linked atoms outside validation input: " + ", ".join(outside)
        else:
            include = not outside
            reason = "linked atoms outside validation input: " + ", ".join(outside)
        if include:
            requirements.append(req)
            included_ids.append(req_id)
        else:
            item = {"requirement_id": req_id, "reason": reason}
            note = (coverage_notes or {}).get(req_id)
            if note:
                item["covered_by"] = note
            excluded.append(item)
    scoped = dict(trace_doc)
    scoped["requirements"] = requirements
    rendered = _canonical_json(scoped)
    metadata = {
        "kind": "atom_subset_matching_validation_input",
        "included_requirement_ids": included_ids,
        "excluded_requirements": excluded,
        "derived_sha256": hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
    }
    return scoped, metadata


def _run_validation_with_scoped_trace(
    agent_repo: Path,
    spec_path: Path,
    traceability_path: Path,
    mumei_bin: str,
    *,
    include_requirements: set[str] | None = None,
    coverage_notes: dict[str, str] | None = None,
) -> tuple[dict, dict]:
    trace_doc = json.loads(traceability_path.read_text(encoding="utf-8"))
    scoped, metadata = _scoped_traceability(
        trace_doc,
        _atom_names(spec_path),
        include_requirements=include_requirements,
        coverage_notes=coverage_notes,
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        scoped_path = Path(tmpdir) / "traceability.scoped.json"
        scoped_path.write_text(_canonical_json(scoped), encoding="utf-8")
        return _run_validation(agent_repo, spec_path, scoped_path, mumei_bin), metadata


def _run_adjacent_validation(
    agent_repo: Path,
    lane_dir: Path,
    traceability_path: Path,
    mumei_bin: str,
) -> tuple[dict, dict]:
    """Validate adjacent_date.mm after regenerating its imported ordinal proof.

    The import verifier requires a fresh proof context for ymd2ord.mm. All
    verifier side effects stay in a temporary copy; pinned certificates and
    contract bytes in the lane are inputs, never rewritten.
    """
    with tempfile.TemporaryDirectory() as tmpdir:
        work = Path(tmpdir)
        for name in ("ymd2ord.mm", "ymd2ord.proof.json", "adjacent_date.mm", "adjacent_date.proof.json"):
            shutil.copyfile(lane_dir / "mumei" / name, work / name)
        seed = subprocess.run(
            [mumei_bin, "verify", "ymd2ord.mm", "--proof-cert", "--json"],
            cwd=work,
            text=True,
            capture_output=True,
            check=False,
            timeout=120,
        )
        if seed.returncode != 0:
            raise SystemExit(f"dependency proof seeding failed for ymd2ord.mm: {(seed.stderr or seed.stdout)[-400:]}")
        return _run_validation_with_scoped_trace(
            agent_repo,
            work / "adjacent_date.mm",
            traceability_path,
            mumei_bin,
            include_requirements={"REQ-R7"},
        )


def _r10_candidate_traceability(candidate_path: Path) -> tuple[dict, dict]:
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    proposed = candidate.get("proposed_traceability_row")
    if not isinstance(proposed, dict):
        raise SystemExit("R10 candidate proposed_traceability_row missing or malformed")
    trace = {
        "schema": "mumei-agent.requirement-traceability/v1",
        "provenance": {
            "kind": "agent_authored_fixture",
            "note": (
                "candidate-scoped proposed traceability for the unapplied R10 "
                "bool-boundary formalization candidate; this is not live row evidence, "
                "not approval, and not authorization to promote REQ-R10"
            ),
        },
        "requirements": [proposed],
        "revision": {
            "number": 0,
            "created_at": candidate.get("created_at"),
            "generator": "scripts/generate_reqlinked_validation.py",
            "change_reason": "validate only the digest-bound proposed REQ-R10 row without consuming live traceability",
        },
    }
    rendered = _canonical_json(trace)
    metadata = {
        "kind": "candidate_scoped_proposed_traceability",
        "live_traceability_used": False,
        "included_requirement_ids": [proposed.get("requirement_id")],
        "derived_sha256": hashlib.sha256(rendered.encode("utf-8")).hexdigest(),
        "boundary": "the input is the candidate's proposed row only; it never evidences live linked_clauses or row promotion",
    }
    return trace, metadata


def _run_r10_bool_boundary_validation(
    agent_repo: Path,
    lane_dir: Path,
    mumei_bin: str,
) -> tuple[dict, dict]:
    """Validate bool_boundary.mm against the candidate's proposed row only.

    The live traceability artifact is intentionally not consumed: REQ-R10 is
    still unformalized there, and candidate validation must not turn into live
    linkage evidence. Imported ordinal proof seeding stays in a temporary copy.
    """
    trace, metadata = _r10_candidate_traceability(lane_dir / R10_BOOL_BOUNDARY["candidate"])
    with tempfile.TemporaryDirectory() as tmpdir:
        work = Path(tmpdir)
        for name in ("ymd2ord.mm", "ymd2ord.proof.json"):
            shutil.copyfile(lane_dir / "mumei" / name, work / name)
        for key in ("spec", "proof_certificate"):
            shutil.copyfile(lane_dir / R10_BOOL_BOUNDARY[key], work / Path(R10_BOOL_BOUNDARY[key]).name)
        seed = subprocess.run(
            [mumei_bin, "verify", "ymd2ord.mm", "--proof-cert", "--json"],
            cwd=work,
            text=True,
            capture_output=True,
            check=False,
            timeout=120,
        )
        if seed.returncode != 0:
            raise SystemExit(f"dependency proof seeding failed for ymd2ord.mm: {(seed.stderr or seed.stdout)[-400:]}")
        trace_path = work / "traceability.r10-candidate.json"
        trace_path.write_text(_canonical_json(trace), encoding="utf-8")
        return _run_validation(agent_repo, work / "bool_boundary.mm", trace_path, mumei_bin), metadata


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
            cwd=tmpdir,
            env={**os.environ, "PYTHONPATH": str(agent_repo)},
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise SystemExit(
                f"validate-spec-artifact failed for {spec_path}: {result.stderr[-400:]}"
            )
        return json.loads(output.read_text(encoding="utf-8"))


def _apply_provenance(doc: dict, lane_dir: Path, spec_rel: str, original_rel: str, trace_rel: str, trace_kind: str, trace_input_path: Path | None = None) -> dict:
    """Attach explicit regeneration provenance and stable relative paths.

    The provenance is what makes this additive rather than history rewriting:
    every input is pinned by digest, the regeneration is dated, and the note
    states plainly that the original artifact is the historical record.
    """
    original_path = lane_dir / Path(original_rel).name
    trace_path = trace_input_path or lane_dir / Path(trace_rel).name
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


def _update_pack(
    pack_path: Path,
    artifact_id: str,
    artifact_rel: str,
    digest: str,
    note: str,
    *,
    after_id: str | None = None,
    extra_fields: dict | None = None,
) -> None:
    pack = json.loads(pack_path.read_text(encoding="utf-8"))
    original_id = after_id or artifact_id.replace("_reqlinked", "")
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
    if extra_fields:
        entry.update(extra_fields)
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

    validation_trace_path = _ymd2ord_r7_chain_trace_input(lane_dir) if lane["lane"] == "real_migration_ymd2ord" else trace_path
    trace_doc = json.loads(validation_trace_path.read_text(encoding="utf-8"))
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
    if lane["lane"] == "real_migration_ymd2ord":
        coverage_notes = {
            "REQ-R7": "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json",
            "REQ-R10": "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json",
        }
        doc, traceability_scope = _run_validation_with_scoped_trace(
            agent_repo, spec_path, validation_trace_path, mumei_bin, coverage_notes=coverage_notes
        )
    else:
        # unrelated lanes keep their existing byte-stable semantics; scoped
        # multi-spec coverage is specific to ymd2ord's importing adjacent atom
        doc = _run_validation(agent_repo, spec_path, trace_path, mumei_bin)
        traceability_scope = None
    doc = _apply_provenance(doc, lane_dir, lane["spec"], lane["original"], lane["traceability"], trace_kind, validation_trace_path)
    if traceability_scope is not None:
        doc["validation_provenance"]["inputs"]["traceability_scope"] = traceability_scope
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


def _validate_trace_provenance(agent_repo: Path, trace_doc: dict, lane_name: str) -> list[str]:
    sys.path.insert(0, str(agent_repo))
    try:
        from agent.requirement_traceability import validate_provenance_block

        provenance_problems = validate_provenance_block(trace_doc)
    finally:
        sys.path.remove(str(agent_repo))
    if not isinstance(trace_doc.get("provenance"), dict):
        return [f"{lane_name}: traceability provenance missing — regeneration requires explicit honest provenance"]
    if provenance_problems:
        return [f"{lane_name}: traceability provenance invalid — refusing to mirror: {'; '.join(provenance_problems)}"]
    return []


def _apply_r7_scoped_provenance(doc: dict, lane_dir: Path, trace_kind: str, scope: dict, trace_input_path: Path) -> dict:
    spec_rel = R7_ADJACENT["spec"]
    trace_rel = R7_ADJACENT["traceability"]
    candidate_path = lane_dir / "r7_formalization_candidate.json"
    dependency_path = lane_dir / "mumei" / "ymd2ord.mm"
    dependency_cert_path = lane_dir / "mumei" / "ymd2ord.proof.json"
    adjacent_cert_path = lane_dir / "mumei" / "adjacent_date.proof.json"
    doc["spec_source"]["path"] = f"scenarios/{lane_dir.name}/{spec_rel}"
    doc["validation_provenance"] = {
        "kind": "scoped_validation_with_traceability",
        "generated_by": "scripts/generate_reqlinked_validation.py",
        "note": (
            "additive scoped validation of the importing adjacent-date spec with "
            "the REQ-R7 traceability subset that matches its atom input; solver and "
            "deterministic evidence freshly recomputed by the mumei-agent validation "
            "implementation after regenerating the ordinal dependency proof from "
            "pinned contract bytes in a temporary copy, never hand-authored; this complements rather than replaces "
            "the primary ymd2ord reqlinked artifact; internal-consistency evidence only — "
            "not approval, business adequacy, extraction fidelity, correctness, host "
            "semantic equivalence, or production acceptance"
        ),
        "inputs": {
            "spec": {
                "path": f"scenarios/{lane_dir.name}/{spec_rel}",
                "sha256": _sha256(lane_dir / spec_rel),
            },
            "traceability": {
                "path": f"scenarios/{lane_dir.name}/{trace_rel}",
                "sha256": _sha256(trace_input_path),
                "kind": trace_kind,
            },
            "traceability_scope": scope,
            "formalization_candidate": {
                "path": f"scenarios/{lane_dir.name}/r7_formalization_candidate.json",
                "sha256": _sha256(candidate_path),
            },
            "dependency_contract": {
                "path": f"scenarios/{lane_dir.name}/mumei/ymd2ord.mm",
                "sha256": _sha256(dependency_path),
            },
            "dependency_proof_certificate": {
                "path": f"scenarios/{lane_dir.name}/mumei/ymd2ord.proof.json",
                "sha256": _sha256(dependency_cert_path),
            },
            "adjacent_proof_certificate": {
                "path": f"scenarios/{lane_dir.name}/mumei/adjacent_date.proof.json",
                "sha256": _sha256(adjacent_cert_path),
            },
        },
    }
    return doc


def generate_r7_adjacent(agent_repo: Path, mumei_bin: str, check: bool) -> list[str]:
    errors: list[str] = []
    lane_dir = ROOT / "scenarios" / R7_ADJACENT["lane"]
    trace_path = lane_dir / R7_ADJACENT["traceability"]
    output_path = lane_dir / R7_ADJACENT["output"]
    artifact_rel = f"scenarios/{R7_ADJACENT['lane']}/{R7_ADJACENT['output']}"
    validation_trace_path = _ymd2ord_r7_chain_trace_input(lane_dir)
    try:
        trace_doc = json.loads(validation_trace_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return [f"{R7_ADJACENT['lane']}: traceability unreadable for scoped adjacent validation: {type(exc).__name__}"]
    provenance_errors = _validate_trace_provenance(agent_repo, trace_doc, R7_ADJACENT["lane"])
    if provenance_errors:
        return provenance_errors
    trace_kind = trace_doc["provenance"]["kind"]
    try:
        doc, scope = _run_adjacent_validation(agent_repo, lane_dir, validation_trace_path, mumei_bin)
    except SystemExit as exc:
        return [f"{R7_ADJACENT['lane']}: scoped adjacent validation failed: {exc}"]
    doc = _apply_r7_scoped_provenance(doc, lane_dir, trace_kind, scope, validation_trace_path)
    validation_errors = _validate_output(doc, agent_repo)
    if validation_errors:
        return [f"{R7_ADJACENT['lane']}: generated scoped artifact invalid: {e}" for e in validation_errors]
    rendered = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if check:
        if not output_path.is_file():
            return [f"{R7_ADJACENT['lane']}: scoped reqlinked artifact missing: {artifact_rel}"]
        if output_path.read_text(encoding="utf-8") != rendered:
            return [f"{R7_ADJACENT['lane']}: committed scoped reqlinked artifact is stale — rerun scripts/generate_reqlinked_validation.py"]
        return []
    output_path.write_text(rendered, encoding="utf-8")
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    _update_pack(
        lane_dir / "evidence" / "pack.json",
        R7_ADJACENT["pack_artifact_id"],
        artifact_rel,
        digest,
        R7_ADJACENT["pack_metadata_note"],
        after_id=R7_ADJACENT["after_pack_artifact_id"],
    )
    return errors


def _apply_r10_candidate_provenance(doc: dict, lane_dir: Path, scope: dict) -> dict:
    spec_rel = R10_BOOL_BOUNDARY["spec"]
    candidate_rel = R10_BOOL_BOUNDARY["candidate"]
    dependency_path = lane_dir / "mumei" / "ymd2ord.mm"
    dependency_cert_path = lane_dir / "mumei" / "ymd2ord.proof.json"
    boundary_cert_path = lane_dir / R10_BOOL_BOUNDARY["proof_certificate"]
    doc["spec_source"]["path"] = f"scenarios/{lane_dir.name}/{spec_rel}"
    doc["validation_provenance"] = {
        "kind": "candidate_scoped_validation_with_proposed_traceability",
        "generated_by": "scripts/generate_reqlinked_validation.py",
        "note": (
            "additive candidate-scoped validation of the unapplied R10 bool-boundary "
            "spec with a proposed traceability input derived from the candidate row; "
            "solver and deterministic evidence freshly recomputed by the mumei-agent "
            "validation implementation after regenerating the ordinal dependency proof "
            "from pinned contract bytes in a temporary copy, never hand-authored; this is "
            "not a live reqlinked shard and does not validate live row linkage or promotion; "
            "internal-consistency evidence only — not approval, business adequacy, "
            "extraction fidelity, correctness, host type-dispatch equivalence, or production acceptance"
        ),
        "inputs": {
            "spec": {
                "path": f"scenarios/{lane_dir.name}/{spec_rel}",
                "sha256": _sha256(lane_dir / spec_rel),
            },
            "formalization_candidate": {
                "path": f"scenarios/{lane_dir.name}/{candidate_rel}",
                "digest_binding": "the candidate pins this validation artifact in one direction; this artifact pins the derived proposed-traceability input digest instead of the candidate bytes, avoiding a circular byte binding",
            },
            "traceability_scope": scope,
            "dependency_contract": {
                "path": f"scenarios/{lane_dir.name}/mumei/ymd2ord.mm",
                "sha256": _sha256(dependency_path),
            },
            "dependency_proof_certificate": {
                "path": f"scenarios/{lane_dir.name}/mumei/ymd2ord.proof.json",
                "sha256": _sha256(dependency_cert_path),
            },
            "boundary_proof_certificate": {
                "path": f"scenarios/{lane_dir.name}/{R10_BOOL_BOUNDARY['proof_certificate']}",
                "sha256": _sha256(boundary_cert_path),
            },
        },
    }
    return doc


def generate_r10_bool_boundary(agent_repo: Path, mumei_bin: str, check: bool) -> list[str]:
    lane_dir = ROOT / "scenarios" / R10_BOOL_BOUNDARY["lane"]
    output_path = lane_dir / R10_BOOL_BOUNDARY["output"]
    artifact_rel = f"scenarios/{R10_BOOL_BOUNDARY['lane']}/{R10_BOOL_BOUNDARY['output']}"
    try:
        doc, scope = _run_r10_bool_boundary_validation(agent_repo, lane_dir, mumei_bin)
    except (OSError, json.JSONDecodeError, SystemExit) as exc:
        return [f"{R10_BOOL_BOUNDARY['lane']}: candidate-scoped R10 validation failed: {exc}"]
    doc = _apply_r10_candidate_provenance(doc, lane_dir, scope)
    validation_errors = _validate_output(doc, agent_repo)
    if validation_errors:
        return [f"{R10_BOOL_BOUNDARY['lane']}: generated candidate-scoped artifact invalid: {e}" for e in validation_errors]
    rendered = json.dumps(doc, indent=2, sort_keys=True) + "\n"
    if check:
        if not output_path.is_file():
            return [f"{R10_BOOL_BOUNDARY['lane']}: candidate-scoped validation artifact missing: {artifact_rel}"]
        if output_path.read_text(encoding="utf-8") != rendered:
            return [f"{R10_BOOL_BOUNDARY['lane']}: committed candidate-scoped R10 validation artifact is stale — rerun scripts/generate_reqlinked_validation.py"]
        return []
    output_path.write_text(rendered, encoding="utf-8")
    digest = hashlib.sha256(rendered.encode("utf-8")).hexdigest()
    _update_pack(
        lane_dir / "evidence" / "pack.json",
        R10_BOOL_BOUNDARY["pack_artifact_id"],
        artifact_rel,
        digest,
        R10_BOOL_BOUNDARY["pack_metadata_note"],
        after_id=R10_BOOL_BOUNDARY["after_pack_artifact_id"],
        extra_fields=R10_BOOL_BOUNDARY["pack_entry_extra"],
    )
    return []


def main() -> int:
    args = build_parser().parse_args()
    agent_repo = _find_agent_repo()
    mumei_bin = _find_mumei_bin()
    errors: list[str] = []
    for lane in LANES:
        errors.extend(generate_lane(lane, agent_repo, mumei_bin, args.check))
    errors.extend(generate_r7_adjacent(agent_repo, mumei_bin, args.check))
    errors.extend(generate_r10_bool_boundary(agent_repo, mumei_bin, args.check))
    if errors:
        for error in errors:
            print(f"ERROR: {error}", file=sys.stderr)
        return 1
    mode = "check" if args.check else "generate"
    print(f"requirement-linked validation {mode}: all lanes clean")
    return 0


if __name__ == "__main__":
    sys.exit(main())
