#!/usr/bin/env python3
"""Consumer re-check for the `_ymd2ord` migration evidence slice."""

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
FIXTURE = ROOT / "scenarios" / "real_migration_ymd2ord"
PACK = FIXTURE / "evidence" / "pack.json"
CHECKER = ROOT / "scripts" / "check_ymd2ord_golden_path.py"
SCHEMA = "mumei-demo.ymd2ord-consumer-recheck/v0"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def find_mumei(root: Path) -> str | None:
    candidates = []
    if os.environ.get("MUMEI_BIN"):
        candidates.append(Path(os.environ["MUMEI_BIN"]))
    candidates.extend(
        [
            root.parent / "mumei" / "target" / "release" / "mumei",
            root.parent / "mumei" / "target" / "debug" / "mumei",
        ]
    )
    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    return shutil.which("mumei")


def verify_contract(root: Path) -> dict:
    binary = find_mumei(root)
    target = root / "scenarios" / "real_migration_ymd2ord" / "mumei" / "ymd2ord.mm"
    if binary is None:
        return {
            "name": "mumei_verification",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": "no mumei binary was available to the consumer",
        }
    with tempfile.TemporaryDirectory() as tmp:
        proc = subprocess.run(
            [binary, "verify", str(target), "--json"],
            cwd=tmp,
            text=True,
            capture_output=True,
            check=False,
            timeout=60,
        )
    return {
        "name": "mumei_verification",
        "edge_class": "finite_observation",
        "status": "established" if proc.returncode == 0 else "failed",
        "detail": "consumer re-ran mumei verify on the digest-pinned .mm artifact"
        if proc.returncode == 0
        else (proc.stderr or proc.stdout).strip()[:500],
    }


def verify_mutation_controls(root: Path) -> dict:
    binary = find_mumei(root)
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    base = fixture / "mumei" / "ymd2ord.mm"
    matrix_path = fixture / "mutation_controls.json"
    if binary is None:
        return {
            "name": "mutation_controls",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": "no mumei binary was available to rerun mutation controls",
        }
    try:
        matrix = load_json(matrix_path)
        text = base.read_text(encoding="utf-8")
    except (OSError, json.JSONDecodeError) as exc:
        return {
            "name": "mutation_controls",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": f"mutation matrix unreadable: {exc}",
        }
    mismatches = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        for mutation in matrix.get("mutations", []):
            old = mutation["old"]
            if old not in text:
                mismatches.append(f"{mutation['id']}: pattern absent")
                continue
            probe = tmp_path / f"{mutation['id']}.mm"
            probe.write_text(text.replace(old, mutation["new"], 1), encoding="utf-8")
            proc = subprocess.run(
                [binary, "verify", str(probe), "--json"],
                cwd=tmp_path,
                text=True,
                capture_output=True,
                check=False,
                timeout=60,
            )
            if mutation["expected"] == "rejected" and proc.returncode == 0:
                mismatches.append(f"{mutation['id']}: should-reject mutation verified")
            elif mutation["expected"] == "accepted_fidelity_gap" and proc.returncode != 0:
                mismatches.append(f"{mutation['id']}: known insensitive mutation unexpectedly failed")
            elif mutation["expected"] not in {"rejected", "accepted_fidelity_gap"}:
                mismatches.append(f"{mutation['id']}: unknown expectation")
    return {
        "name": "mutation_controls",
        "edge_class": "finite_observation",
        "status": "established" if not mismatches else "failed",
        "detail": "consumer reran the pinned mutation-control matrix"
        if not mismatches
        else "; ".join(mismatches)[:500],
    }


def validate_agent_spec_quality(root: Path) -> dict:
    """Validate the additive agent specification-quality artifact.

    The generated artifact is environment-dependent (it needs a sibling
    mumei-agent checkout and a live solver), so it is deliberately not
    digest-pinned in the pack — pinning generated content would be false
    precision. Instead the consumer re-derives it and validates integrity
    and classification: correct schema, statuses inside the documented
    vocabulary, deterministic-generation provenance, and no promotion of
    generated content into approval evidence. An unavailable environment is
    not_established, never a failure — but a malformed or overclaiming
    artifact is."""
    producer = root / "scripts" / "agent_spec_quality_ymd2ord.py"
    if not producer.is_file():
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": "agent spec-quality producer script absent",
        }
    with tempfile.TemporaryDirectory() as tmp:
        out_path = Path(tmp) / "agent-spec-quality.json"
        env = dict(os.environ)
        binary = find_mumei(root)
        if binary:
            env["MUMEI_BIN"] = binary
        proc = subprocess.run(
            [sys.executable, str(producer), "--output", str(out_path)],
            cwd=root,
            text=True,
            capture_output=True,
            check=False,
            timeout=600,
            env=env,
        )
        # read inside the with-block: the temporary directory is deleted on
        # exit, so any file access must happen here
        artifact_text = out_path.read_text(encoding="utf-8") if out_path.is_file() else None
    if proc.returncode != 0 or artifact_text is None:
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": f"producer failed: {(proc.stderr or proc.stdout).strip()[:300]}",
        }
    try:
        artifact = json.loads(artifact_text)
    except json.JSONDecodeError:
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": "producer output was not parseable JSON",
        }
    if artifact.get("schema") != "mumei-demo.ymd2ord-agent-spec-quality/v0":
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": "unexpected artifact schema — integrity violation",
        }
    if artifact.get("status") == "not_established":
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "not_established",
            "detail": f"additive agent evidence unavailable here: {artifact.get('reason', 'unknown')}",
        }
    # established artifact: validate classification integrity
    problems = []
    if artifact.get("provenance") != "deterministic-generation":
        problems.append("provenance is not deterministic-generation")
    fidelity = artifact.get("contract_fidelity", {})
    if fidelity.get("schema") != "mumei-agent.contract-fidelity/v1":
        problems.append("missing or wrong contract-fidelity schema")
    allowed = {"supported", "weak", "unsupported", "contradicted", "needs_review"}
    for contract in fidelity.get("contracts", []):
        if contract.get("status") not in allowed:
            problems.append(f"contract status outside vocabulary: {contract.get('status')}")
    boundary = fidelity.get("trust_boundary", "")
    if "not semantic equivalence" not in boundary or "adequacy" not in boundary:
        problems.append("fidelity trust boundary missing or weakened")
    # Traceability integrity: when the artifact wires requirement
    # traceability, its provenance must be honestly declared (agent-authored fixture post-#525) and
    # every linked atom must exist in the reviewed contract. Mined,
    # LLM-only or typo'd links fail closed — they must never read as
    # curated evidence.
    embedded_trace = fidelity.get("spec_validation_artifact", {})
    if fidelity.get("inputs", {}).get("traceability") == "present":
        provenance = artifact.get("traceability_provenance") or {}
        if provenance.get("kind") != "agent_authored_fixture":
            problems.append(
                "traceability provenance is not explicitly agent_authored_fixture — "
                "human-implying provenance requires a recorded review reference (mumei-agent#1548)"
            )
        contract_text = (root / "scenarios" / "real_migration_ymd2ord" / "mumei" / "ymd2ord.mm").read_text(encoding="utf-8")
        atom_names = set(re.findall(r"atom\s+([A-Za-z_][A-Za-z0-9_]*)", contract_text))
        trace_path = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
        try:
            trace_doc = json.loads(trace_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            trace_doc = {}
            problems.append("wired traceability fixture unreadable")
        for req in trace_doc.get("requirements", []):
            for link in req.get("linked_clauses", []):
                if link.get("atom") not in atom_names:
                    problems.append(f"traceability link targets absent atom: {link.get('atom')}")
        if embedded_trace.get("requirements") is None:
            problems.append("per-requirement validation roll-up missing despite wired traceability")
    if problems:
        return {
            "name": "agent_spec_quality",
            "edge_class": "finite_observation",
            "status": "failed",
            "detail": "; ".join(problems)[:500],
        }
    fidelity_status = fidelity.get("contracts", [{}])[0].get("status", "unknown")
    return {
        "name": "agent_spec_quality",
        "edge_class": "finite_observation",
        "status": "established",
        "detail": f"consumer re-derived and validated additive agent evidence (fidelity: {fidelity_status}); "
        "it evidences contract strength only — never approval, host equivalence, or adequacy",
    }


def _trace_snapshot(entry: dict) -> dict | None:
    if entry is None:
        return None
    raw_links = entry.get("linked_clauses", [])
    if not isinstance(raw_links, list):
        raw_links = []
    links = sorted(
        (dict(link) for link in raw_links if isinstance(link, dict)),
        key=lambda link: (link.get("atom", ""), link.get("clause_type", ""), link.get("clause_text", "")),
    )
    return {"status": entry.get("status"), "linked_clauses": links}


def validate_epoch_refinement(root: Path) -> dict:
    """Validate the retrospective epoch-ordinal refinement chain.

    This is a deterministic structural cross-check of pinned artifacts, not
    approval evidence. The consumer revalidates exact before/after linkage
    snapshots and the mandatory rationale/approval semantics instead of
    trusting the producer's refinement narrative.
    """
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    before_path = fixture / "agent_traceability_before_epoch_refinement.json"
    after_path = fixture / "agent_traceability.json"
    review_path = fixture / "epoch_ordinal_refinement_review.json"
    name = "epoch_ordinal_refinement_chain_validation"
    edge_class = "finite_observation"
    if not all(path.is_file() for path in (before_path, after_path, review_path)):
        return {
            "name": name,
            "edge_class": edge_class,
            "status": "not_established",
            "detail": "refinement-chain artifact absent; absence is not evidence for or against the refinement",
        }
    try:
        before = load_json(before_path)
        after = load_json(after_path)
        review = load_json(review_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": f"artifact unreadable: {exc}"}

    if not all(isinstance(doc, dict) for doc in (before, after, review)):
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "refinement artifact top-level JSON values must be objects"}

    problems: list[str] = []
    if before.get("schema") != "mumei-agent.requirement-traceability/v1":
        problems.append("before artifact has wrong traceability schema")
    if after.get("schema") != "mumei-agent.requirement-traceability/v1":
        problems.append("after artifact has wrong traceability schema")
    if review.get("schema") != "mumei-agent.spec-refinement-review/v1":
        problems.append("review artifact has wrong refinement schema")
    before_provenance = before.get("provenance", {})
    after_provenance = after.get("provenance", {})
    before_note = before_provenance.get("note", "") if isinstance(before_provenance, dict) else ""
    if not isinstance(before_provenance, dict) or before_provenance.get("kind") != "agent_authored_fixture":
        problems.append("before provenance is not explicitly agent_authored_fixture")
    elif "reconstruction" not in before_note.lower():
        problems.append("before provenance does not disclose retrospective reconstruction")
    if not isinstance(after_provenance, dict) or after_provenance.get("kind") != "agent_authored_fixture":
        problems.append("after provenance is not explicitly agent_authored_fixture")
    boundary = review.get("evidence_boundary", "")
    if not isinstance(boundary, str) or "not approval" not in boundary or "host semantic equivalence" not in boundary or "business-domain adequacy" not in boundary:
        problems.append("refinement evidence boundary missing or weakened")

    before_entries = {entry.get("requirement_id"): entry for entry in before.get("requirements", []) if isinstance(entry, dict)}
    after_entries = {entry.get("requirement_id"): entry for entry in after.get("requirements", []) if isinstance(entry, dict)}
    refinements = review.get("refinements", []) if isinstance(review.get("refinements"), list) else []
    review_entries = {entry.get("requirement_id"): entry for entry in refinements if isinstance(entry, dict)}
    expected_ids = set(before_entries) | set(after_entries)
    if set(review_entries) != expected_ids:
        problems.append("refinement entries do not cover exactly the union of before/after requirement ids")
    if len(review_entries) != len(refinements):
        problems.append("duplicate or malformed refinement requirement ids")

    for label, entries in (("before", before_entries), ("after", after_entries)):
        for rid, entry in entries.items():
            links = entry.get("linked_clauses", []) if isinstance(entry, dict) else []
            if not isinstance(links, list) or any(not isinstance(link, dict) for link in links):
                problems.append(f"{rid}: {label} traceability linked_clauses malformed")

    for rid in expected_ids & set(review_entries):
        entry = review_entries[rid]
        if entry.get("before") != _trace_snapshot(before_entries.get(rid)):
            problems.append(f"{rid}: before snapshot inconsistent with before artifact")
        if entry.get("after") != _trace_snapshot(after_entries.get(rid)):
            problems.append(f"{rid}: after snapshot inconsistent with after artifact")
        approval = entry.get("approval", {})
        if not isinstance(approval, dict):
            problems.append(f"{rid}: approval must be an object")
        elif approval.get("state") not in {"unreviewed", "human_reviewed", "rejected"}:
            problems.append(f"{rid}: approval state outside vocabulary")
        elif approval.get("state") in {"human_reviewed", "rejected"} and not approval.get("actor"):
            problems.append(f"{rid}: reviewed/rejected approval without actor")
        if isinstance(approval, dict) and approval.get("state") == "approved":
            problems.append(f"{rid}: approval laundering vocabulary detected")

    r4 = review_entries.get("REQ-R4", {})
    if r4.get("change_type") != "modified":
        problems.append("REQ-R4 epoch correction is not represented as modified")
    if r4.get("weakening") is not True:
        problems.append("REQ-R4 conservative possible-weakening flag missing")
    if not r4.get("rationale"):
        problems.append("REQ-R4 weakening/correction lacks rationale")
    r4_approval = r4.get("approval", {})
    if not isinstance(r4_approval, dict) or r4_approval.get("state") != "unreviewed":
        problems.append("REQ-R4 artifact creation must not claim review approval")
    def first_clause_text(snapshot: dict | None) -> str:
        links = (snapshot or {}).get("linked_clauses", [])
        if not isinstance(links, list) or not links or not isinstance(links[0], dict):
            return ""
        return links[0].get("clause_text", "")

    before_text = first_clause_text(r4.get("before"))
    after_text = first_clause_text(r4.get("after"))
    if "719162" not in before_text or "719163" in before_text:
        problems.append("before R4 clause does not contain exactly the erroneous epoch constant")
    if "719163" not in after_text or "719162" in after_text:
        problems.append("after R4 clause does not contain exactly the corrected epoch constant")
    impacted = {(item.get("direction"), item.get("clause_text")) for item in r4.get("impacted_clauses", []) if isinstance(item, dict)}
    if ("removed", before_text) not in impacted or ("added", after_text) not in impacted:
        problems.append("REQ-R4 impacted clauses do not preserve the exact removed/added linkage")
    evidence_refs = r4.get("evidence_refs", [])
    if not isinstance(evidence_refs, list) or any(not isinstance(ref, str) for ref in evidence_refs):
        problems.append("REQ-R4 evidence_refs must be a list of strings")
    else:
        for ref in evidence_refs:
            if not (root / ref).is_file():
                problems.append(f"REQ-R4 evidence reference missing: {ref}")

    modified = sorted(rid for rid, entry in review_entries.items() if entry.get("change_type") == "modified")
    if modified != ["REQ-R4"]:
        problems.append(f"unexpected modified requirements: {modified}")
    for rid, entry in review_entries.items():
        if rid != "REQ-R4" and entry.get("change_type") != "unchanged":
            problems.append(f"{rid}: epoch correction chain contains unrelated {entry.get('change_type')} change")
        if entry.get("change_type") in {"added", "dropped"} and not entry.get("rationale"):
            problems.append(f"{rid}: added/dropped requirement lacks rationale")
        if entry.get("weakening") and not entry.get("rationale"):
            problems.append(f"{rid}: weakening lacks rationale")

    if problems:
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "; ".join(problems)[:500]}
    return {
        "name": name,
        "edge_class": edge_class,
        "status": "established",
        "detail": "consumer revalidated exact before/after linkage, rationale, approval state, and evidence boundary for the epoch correction; this is refinement evidence, not approval or host-equivalence proof",
    }


def recheck(root: Path = ROOT) -> dict:
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    pack_path = fixture / "evidence" / "pack.json"
    errors: list[str] = []
    try:
        pack = load_json(pack_path)
    except (OSError, json.JSONDecodeError) as exc:
        pack = {}
        errors.append(f"evidence pack unreadable: {exc}")
    if pack.get("schema") != "mumei-demo.ymd2ord-evidence-pack/v0":
        errors.append("unexpected evidence pack schema")

    artifact_results = []
    for artifact in pack.get("artifacts", []):
        path = root / artifact["path"]
        result = {
            "name": artifact["id"],
            "edge_class": artifact["edge_class"],
            "status": "established",
            "detail": "consumer recomputed the artifact sha256",
        }
        if artifact.get("role"):
            result["role"] = artifact["role"]
        if artifact.get("role") == "provenance_only" and artifact.get("adoption_evidence") is not False:
            result["status"] = "failed"
            result["detail"] = "provenance-only artifact is incorrectly marked as adoption evidence"
            errors.append(f"provenance-only artifact marked as adoption evidence: {artifact['id']}")
        if not path.is_file():
            result["status"] = "failed"
            result["detail"] = "artifact missing"
            errors.append(f"artifact missing: {artifact['path']}")
        else:
            actual = sha256(path)
            if actual != artifact.get("sha256"):
                result["status"] = "failed"
                result["detail"] = "sha256 mismatch"
                errors.append(f"sha256 mismatch: {artifact['path']}")
        artifact_results.append(result)

    checker_path = root / "scripts" / "check_ymd2ord_golden_path.py"
    checker_proc = subprocess.run(
        [sys.executable, str(checker_path)],
        cwd=root,
        text=True,
        capture_output=True,
        check=False,
    )
    fixture_check = {
        "name": "fixture_checker_and_host_observations",
        "edge_class": "finite_observation",
        "status": "established" if checker_proc.returncode == 0 else "failed",
        "detail": "consumer reran deterministic requirement and host-observation checks"
        if checker_proc.returncode == 0
        else (checker_proc.stderr or checker_proc.stdout).strip()[:500],
    }
    if checker_proc.returncode != 0:
        errors.append("fixture checker failed")

    verification = verify_contract(root)
    if verification["status"] == "failed":
        errors.append("consumer mumei verification failed")

    mutations = verify_mutation_controls(root)
    if mutations["status"] == "failed":
        errors.append("consumer mutation-control re-check failed")

    agent_quality = validate_agent_spec_quality(root)
    if agent_quality["status"] == "failed":
        errors.append("agent spec-quality artifact failed integrity validation")

    refinement = validate_epoch_refinement(root)
    if refinement["status"] == "failed":
        errors.append("epoch ordinal refinement-chain validation failed")

    gaps = [
        {
            "name": "host_semantic_equivalence",
            "edge_class": "not_established",
            "detail": "finite host observations and contract verification do not establish whole-domain host semantic equivalence",
        },
        {
            "name": "business_domain_adequacy",
            "edge_class": "not_established",
            "detail": "domain adequacy requires human/external evidence; mathematics does not establish it",
        },
        {
            "name": "years_before_1970",
            "edge_class": "not_established",
            "detail": "the reviewed first contract domain starts at year 1970; earlier years remain needs_review",
        },
        {
            "name": "constructor_month_invariant_correspondence",
            "edge_class": "assumed_correspondence",
            "detail": "month validity is a caller assumption informed by normal host construction, not an independently established private-method invariant",
        },
        {
            "name": "invalid_date_host_behavior",
            "edge_class": "unsupported",
            "detail": "the reviewed contract deliberately excludes invalid dates rather than claiming host behavior for them",
        },
    ]
    edges = artifact_results + [fixture_check, verification, mutations, agent_quality, refinement]
    return {
        "schema": SCHEMA,
        "candidate": "dateutil.tz._tzfile._CalendarOffset._ymd2ord",
        "ok": not errors,
        "errors": errors,
        "edges": edges,
        "edges_not_established": gaps,
        "summary": {
            "established": sum(edge["status"] == "established" for edge in edges),
            "failed": sum(edge["status"] == "failed" for edge in edges),
            "not_established": sum(edge["status"] == "not_established" for edge in edges) + len(gaps),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = recheck()
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for edge in report["edges"]:
            print(f"{edge['status']} [{edge['edge_class']}] {edge['name']}: {edge['detail']}")
        print("not established:")
        for gap in report["edges_not_established"]:
            print(f"- {gap['name']}: {gap['detail']}")
        print(f"overall: {'PASS' if report['ok'] else 'FAIL'}")
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
