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
    # every linked atom must exist in the agent-drafted contract. Mined,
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
        atom_names = set(re.findall(r"^atom\s+([A-Za-z_][A-Za-z0-9_]*)", contract_text, flags=re.MULTILINE))
        trace_path = root / "scenarios" / "real_migration_ymd2ord" / "agent_traceability.json"
        try:
            trace_doc = json.loads(trace_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            trace_doc = {}
            problems.append("wired traceability fixture unreadable")
        scope = artifact.get("traceability_scope") or {}
        excluded = scope.get("excluded_requirements") if isinstance(scope.get("excluded_requirements"), list) else []
        disclosed_r7_scope = any(
            isinstance(item, dict)
            and item.get("requirement_id") == "REQ-R7"
            and "adjacent_epoch_day" in str(item.get("reason", ""))
            and item.get("covered_by") == "scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json"
            for item in excluded
        )
        disclosed_r10_scope = any(
            isinstance(item, dict)
            and item.get("requirement_id") == "REQ-R10"
            and all(atom in str(item.get("reason", "")) for atom in ("bool_to_i64", "int_like_to_i64", "ymd2ord_int_like_epoch_day"))
            and item.get("covered_by") == "scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json"
            for item in excluded
        )
        for req in trace_doc.get("requirements", []):
            links = req.get("linked_clauses", []) if isinstance(req.get("linked_clauses"), list) else []
            outside = sorted({link.get("atom") for link in links if isinstance(link, dict) and link.get("atom") not in atom_names})
            if not outside:
                continue
            if req.get("requirement_id") == "REQ-R7" and outside == ["adjacent_epoch_day"] and disclosed_r7_scope:
                continue
            if req.get("requirement_id") == "REQ-R10" and outside == ["bool_to_i64", "int_like_to_i64", "ymd2ord_int_like_epoch_day"] and disclosed_r10_scope:
                continue
            for atom in outside:
                problems.append(f"traceability link targets absent atom without disclosed scoped validation coverage: {atom}")
        embedded_rows = embedded_trace.get("requirements")
        if embedded_rows is None:
            problems.append("per-requirement validation roll-up missing despite wired traceability")
        elif any(row.get("requirement_id") in {"REQ-R7", "REQ-R10"} for row in embedded_rows if isinstance(row, dict)):
            problems.append("ymd2ord-only roll-up must scope externally validated linked rows out instead of fabricating a dangling-link verdict")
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
    # the after artifact is the FROZEN post-epoch snapshot — never the live
    # agent_traceability.json, which legitimately evolves through later
    # decision applications; confusing the two was a validator design defect
    after_path = fixture / "agent_traceability_after_epoch_refinement.json"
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




def _diff_paths(obj_a, obj_b, path=""):
    """Recursive exact-shape diff — returns sorted list of leaf paths that differ.
    Used to prove that post-epoch divergence is exactly the disclosed decision
    applications and nothing else; any additional differing path is a hidden edit."""
    diffs = []
    if type(obj_a) is not type(obj_b):
        return [path or "$"]
    if isinstance(obj_a, dict):
        for key in sorted(set(obj_a) | set(obj_b)):
            child = f"{path}.{key}" if path else key
            if key not in obj_a or key not in obj_b:
                diffs.append(child)
            else:
                diffs.extend(_diff_paths(obj_a[key], obj_b[key], child))
    elif isinstance(obj_a, list):
        if len(obj_a) != len(obj_b):
            diffs.append((path or "$") + ".length")
        else:
            for index, (item_a, item_b) in enumerate(zip(obj_a, obj_b)):
                diffs.extend(_diff_paths(item_a, item_b, f"{path}[{index}]"))
    elif obj_a != obj_b:
        diffs.append(path or "$")
    return diffs


def _apply_r7_formalization(root: Path, current: bytes) -> bytes:
    """Apply only the disclosed R7 formalization evidence transition.

    The application artifact is a trust boundary: this replay accepts it only
    when the candidate consumer checker validates the exact clause/digest and
    scoped-validation evidence chain, and when the pinned before-bytes match
    the bytes derived from the recorded human-decision applications.
    """
    import importlib.util

    checker_path = root / "scripts" / "check_ymd2ord_r7_formalization_candidate.py"
    spec = importlib.util.spec_from_file_location("ymd2ord_r7_candidate_checker_for_replay", checker_path)
    module = importlib.util.module_from_spec(spec)
    if spec.loader is None:
        raise ValueError("R7 formalization checker could not be loaded")
    spec.loader.exec_module(module)
    problems = module.validate_candidate(root)
    if problems:
        raise ValueError("R7 formalization evidence invalid: " + "; ".join(problems)[:240])
    directory = root / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization"
    before = (directory / "requirements.before.json").read_bytes()
    after = (directory / "requirements.after.json").read_bytes()
    if current != before:
        raise ValueError("R7 formalization before-bytes do not match the replayed decision state")
    return after


def _apply_r10_formalization(root: Path, current: bytes) -> bytes:
    """Apply only the disclosed R10 formalization evidence transition."""
    import importlib.util

    checker_path = root / "scripts" / "check_ymd2ord_r10_formalization_application.py"
    spec = importlib.util.spec_from_file_location("ymd2ord_r10_application_checker_for_replay", checker_path)
    module = importlib.util.module_from_spec(spec)
    if spec.loader is None:
        raise ValueError("R10 formalization application checker could not be loaded")
    spec.loader.exec_module(module)
    problems = module.validate_application(root)
    if problems:
        raise ValueError("R10 formalization evidence invalid: " + "; ".join(problems)[:240])
    directory = root / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization"
    before = (directory / "requirements.before.json").read_bytes()
    after = (directory / "requirements.after.json").read_bytes()
    if current != before:
        raise ValueError("R10 formalization before-bytes do not match the replayed decision state")
    return after


def _replay_post_r11_accepts(root: Path, initial: bytes, live: bytes) -> bytes:
    if initial == live:
        return initial
    from apply_ingested_decision import apply_decided_row_transition
    from ingest_human_decision import ingest_event, load_policy, strict_loads
    from run_decision_rehearsal import open_row_ids

    lane = "real_migration_ymd2ord"
    policy = load_policy(root / "policy" / "authorized_decision_actors.json")
    proofs_dir = root / "proofs" / "human-decision-application"
    current = initial
    for row in ("R7", "R10"):
        directory = proofs_dir / f"ymd2ord-{row.lower()}-decided"
        event_bytes = (directory / "external-event.retrieval-recorded.json").read_bytes()
        event = strict_loads(event_bytes.decode("utf-8"))
        packet = (directory / "decision-packet.consumed.json").read_bytes()
        app = strict_loads((directory / "application.json").read_text(encoding="utf-8"))
        reqs = strict_loads(current.decode("utf-8"))
        result = ingest_event(event, packet_bytes=packet, open_rows=open_row_ids(reqs), lane=lane, row=row, policy=policy)
        if result.get("status") != "validated" or result["decision_record"]["decision"] != "accept":
            raise ValueError(f"{row}: accept event did not validate against its consumed packet")
        ids = app["input_identities"]
        if (app["lane"], app["row"], app["decision"]) != (lane, row, "accept") or (
            ids["event_record_sha256"], ids["packet_sha256"], ids["requirements_sha256"]
        ) != tuple(hashlib.sha256(data).hexdigest() for data in (event_bytes, packet, current)):
            raise ValueError(f"{row}: accept application inputs diverge")
        if strict_loads(packet.decode("utf-8"))["formalization"]["state"] != "absent":
            raise ValueError(f"{row}: consumed packet does not record absent formalization")
        verification = app["revalidation"]
        if (verification["status"], verification["verifier_status"], verification["spec_sha256"]) != (
            "measured", "success", sha256(root / "scenarios" / lane / "mumei" / "ymd2ord.mm"),
        ):
            raise ValueError(f"{row}: accept application is missing spec-bound measured-success revalidation")
        after, row_changes, doc_changes = apply_decided_row_transition(
            current.decode("utf-8"), row, "accept", event["event"]["url"], unformalized_accept=True,
        )
        current = after.encode()
        if current != (directory / "requirements.after.json").read_bytes() or (
            row_changes, doc_changes
        ) != (app["row_field_changes"], app["document_field_changes"]):
            raise ValueError(f"{row}: accept application changes do not match the after-bytes")
        if current == live:
            return current
    try:
        current = _apply_r7_formalization(root, current)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError) as exc:
        raise ValueError(f"derived requirements bytes do not match the live requirements and the R7 formalization lane cannot explain them: {exc}") from exc
    if current == live:
        return current
    try:
        current = _apply_r10_formalization(root, current)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, ImportError) as exc:
        raise ValueError(f"derived requirements bytes do not match the live requirements and the R10 formalization lane cannot explain them: {exc}") from exc
    if current == live:
        return current
    raise ValueError("derived requirements bytes do not match the live requirements")


def validate_decision_chain_extension(root: Path) -> dict:
    """Validate that post-epoch divergence of the live traceability from the
    frozen post-epoch snapshot is exactly the recorded decision application —
    nothing more. Historical artifacts are never rewritten: a divergence the
    decision evidence cannot explain is a hidden edit and fails closed. This
    is internal-consistency evidence only — never approval, correctness,
    adequacy, or semantic equivalence."""
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    frozen_path = fixture / "agent_traceability_after_epoch_refinement.json"
    current_path = fixture / "agent_traceability.json"
    evidence_dir = root / "proofs" / "human-decision-application" / "ymd2ord-r11"
    name = "decision_application_chain_extension"
    edge_class = "finite_observation"

    if not frozen_path.is_file() or not current_path.is_file():
        return {"name": name, "edge_class": edge_class, "status": "not_established",
                "detail": "frozen or current traceability artifact absent — divergence cannot be evaluated"}
    try:
        frozen = load_json(frozen_path)
        current = load_json(current_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": f"traceability artifact unreadable: {exc}"}
    if not isinstance(frozen, dict) or not isinstance(current, dict):
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "traceability artifacts must be objects"}

    # fail-closed byte-exactness of the frozen snapshot: the frozen artifact
    # must hash to the pinned pre-decision digest recorded in its external
    # provenance manifest — no encoding drift, no added keys, no semantic-only
    # equality. The pinned digest is reconstruction metadata, not approval.
    provenance_path = fixture / "agent_traceability_after_epoch_refinement.provenance.json"
    if not provenance_path.is_file():
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "frozen artifact provenance manifest absent — pre-decision byte-exactness cannot be established"}
    try:
        provenance = load_json(provenance_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": f"frozen artifact provenance unreadable: {exc}"}
    if not isinstance(provenance, dict) or provenance.get("kind") != "frozen_post_epoch_refinement_snapshot_provenance":
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "frozen artifact provenance kind mismatch"}
    pinned = provenance.get("source_digest_sha256")
    if not isinstance(pinned, str) or len(pinned) != 64:
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "frozen artifact provenance missing source digest pin"}
    import hashlib
    actual = hashlib.sha256(frozen_path.read_bytes()).hexdigest()
    if actual != pinned:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "frozen artifact bytes diverge from pinned pre-decision digest — the snapshot is not byte-exact"}

    diffs = _diff_paths(frozen, current)
    if not diffs:
        if evidence_dir.is_dir() or (root / "proofs" / "human-decision-application" / "ymd2ord-r7-formalization").is_dir() or (root / "proofs" / "human-decision-application" / "ymd2ord-r10-formalization").is_dir():
            return {"name": name, "edge_class": edge_class, "status": "failed",
                    "detail": "live traceability exactly matches the frozen pre-decision snapshot even though recorded decision/formalization applications exist — hidden rollback or missing application fails closed"}
        return {"name": name, "edge_class": edge_class, "status": "established",
                "detail": "no post-epoch divergence — live traceability exactly matches the frozen post-epoch snapshot"}

    # a divergence exists: it must be exactly the recorded R11 narrow_domain
    # application — missing or contradicting extension evidence never explains it
    if not evidence_dir.is_dir():
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": f"post-epoch divergence {diffs[:5]} present but no decision-application evidence directory exists — unexplained mutation fails closed"}
    try:
        event = load_json(evidence_dir / "external-event.retrieval-recorded.json")
        application = load_json(evidence_dir / "application.json")
        requirements_after_bytes = (evidence_dir / "requirements.after.json").read_bytes()
        packet_bytes = (evidence_dir / "decision-packet.consumed.json").read_bytes()
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": f"post-epoch divergence present but extension evidence unreadable: {exc} — unexplained mutation fails closed"}

    if not isinstance(event, dict) or not isinstance(application, dict):
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "decision-application event or application artifact is not an object — malformed evidence fails closed"}

    problems: list[str] = []
    current_rows_value = current.get("requirements")
    current_rows = current_rows_value if isinstance(current_rows_value, list) else []
    if not isinstance(current_rows_value, list):
        problems.append("live traceability requirements rows malformed — fail closed")
    r11_indices = [i for i, r in enumerate(current_rows) if isinstance(r, dict) and r.get("requirement_id") == "REQ-R11"]
    r7_indices = [i for i, r in enumerate(current_rows) if isinstance(r, dict) and r.get("requirement_id") == "REQ-R7"]
    r10_indices = [i for i, r in enumerate(current_rows) if isinstance(r, dict) and r.get("requirement_id") == "REQ-R10"]
    if len(r11_indices) != 1:
        problems.append("REQ-R11 row not exactly once in live traceability")
    if len(r7_indices) != 1:
        problems.append("REQ-R7 row not exactly once in live traceability")
    if len(r10_indices) != 1:
        problems.append("REQ-R10 row not exactly once in live traceability")
    body = event.get("event", {}).get("body", "") if isinstance(event, dict) else ""
    try:
        command = json.loads(body) if isinstance(body, str) else {}
    except json.JSONDecodeError:
        command = {}
        problems.append("extension event command body unparseable")
    if command.get("decision") != "narrow_domain" or command.get("requirement_id") != "R11" or command.get("lane") != "real_migration_ymd2ord":
        problems.append("extension event command does not pin exactly narrow_domain/R11/real_migration_ymd2ord")
    if application.get("decision") != "narrow_domain" or application.get("row") != "R11":
        problems.append("application artifact does not bind narrow_domain/R11")
    actions = application.get("refinement_actions")
    if not isinstance(actions, list) or not any("R11" in str(a) and "formalized" in str(a) for a in actions):
        problems.append("application records no R11 formalization transition")
    revalidation = application.get("revalidation")
    if not isinstance(revalidation, dict) or revalidation.get("status") != "measured" or revalidation.get("verifier_status") != "success":
        problems.append("application revalidation was not measured-success — a status transition without it contradicts the application contract")
    narrowing = application.get("narrowing")
    if not isinstance(narrowing, dict) or narrowing.get("status") not in ("confirmatory", "strengthened"):
        status = narrowing.get("status") if isinstance(narrowing, dict) else type(narrowing).__name__
        problems.append(f"application narrowing status {status!r} is not a successful mechanical outcome")

    import hashlib as _hl
    after_digest = _hl.sha256(requirements_after_bytes).hexdigest()
    try:
        live_requirements = (fixture / "requirements.json").read_bytes()
        live_after = _replay_post_r11_accepts(root, requirements_after_bytes, live_requirements)
    except (OSError, ValueError, KeyError, TypeError, ImportError) as exc:
        live_after = requirements_after_bytes
        problems.append(f"application requirements.after.json digest does not match live requirements bytes — {exc}")
    provenance = current.get("provenance")
    if not isinstance(provenance, dict):
        problems.append("live traceability provenance malformed — requirements digest pin unavailable")
        pinned = None
    else:
        pinned = provenance.get("requirements_sha256")
    if pinned != _hl.sha256(live_after).hexdigest():
        problems.append("live traceability requirements digest pin does not match the application after-bytes digest")
    try:
        packet_doc = json.loads(packet_bytes)
    except json.JSONDecodeError:
        packet_doc = None
        problems.append("consumed packet bytes unparseable — stale or fabricated retirement evidence")
    if isinstance(packet_doc, dict) and (packet_doc.get("requirement_id") != "R11" or packet_doc.get("lane") != "real_migration_ymd2ord"):
        problems.append("consumed packet does not pin exactly R11/real_migration_ymd2ord — wrong or stale packet")

    # exact-divergence closure: only the disclosed R11/R7/R10 row transitions and
    # the digest re-pin may differ — anything else is a hidden edit, and even
    # an expected divergence absent from this list means the transition is not applied
    allowed = {"provenance.requirements_sha256"}
    for i in r11_indices:
        allowed.add(f"requirements[{i}].status")
    for i in r7_indices:
        allowed.update({f"requirements[{i}].status", f"requirements[{i}].rationale", f"requirements[{i}].linked_clauses.length"})
    for i in r10_indices:
        allowed.update({f"requirements[{i}].status", f"requirements[{i}].rationale", f"requirements[{i}].linked_clauses.length"})
    unexpected = [d for d in diffs if d not in allowed]
    missing = sorted(allowed - set(diffs)) if len(r11_indices) == 1 and len(r7_indices) == 1 and len(r10_indices) == 1 else []
    if unexpected:
        problems.append(f"hidden post-epoch edits outside the disclosed decision application: {unexpected[:5]}")
    exactly_once = len(r11_indices) == 1 and len(r7_indices) == 1 and len(r10_indices) == 1
    if exactly_once and missing:
        problems.append(f"disclosed decision application not actually reflected: {missing}")
    elif exactly_once:
        idx = r11_indices[0]
        frozen_rows_value = frozen.get("requirements")
        frozen_rows = frozen_rows_value if isinstance(frozen_rows_value, list) else []
        if not isinstance(frozen_rows_value, list):
            problems.append("frozen traceability requirements rows malformed — fail closed")
        before_status = frozen_rows[idx].get("status") if len(frozen_rows) > idx and isinstance(frozen_rows[idx], dict) else None
        after_status = current_rows[idx].get("status")
        if before_status != "needs_review" or after_status != "formalized":
            problems.append(f"R11 transition {before_status!r} -> {after_status!r} is not exactly needs_review -> formalized")
        frozen_links = _trace_snapshot(frozen_rows[idx] if len(frozen_rows) > idx and isinstance(frozen_rows[idx], dict) else {})
        current_links = _trace_snapshot(current_rows[idx])
        if (frozen_links or {}).get("linked_clauses") != (current_links or {}).get("linked_clauses"):
            problems.append("R11 linked clauses changed — linkage edits are not part of the disclosed decision application")

        r7_idx = r7_indices[0]
        frozen_r7 = frozen_rows[r7_idx] if len(frozen_rows) > r7_idx and isinstance(frozen_rows[r7_idx], dict) else {}
        current_r7 = current_rows[r7_idx]
        if frozen_r7.get("status") != "unformalized" or current_r7.get("status") != "formalized":
            problems.append(f"R7 transition {frozen_r7.get('status')!r} -> {current_r7.get('status')!r} is not exactly unformalized -> formalized")
        try:
            candidate = load_json(fixture / "r7_formalization_candidate.json")
            proposed_links = ((candidate.get("proposed_traceability_row") or {}).get("linked_clauses") or [])
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            proposed_links = []
        if current_r7.get("linked_clauses") != proposed_links or not proposed_links:
            problems.append("R7 live linked clauses do not exactly match the digest-pinned formalization candidate")
        rationale = str(current_r7.get("rationale", ""))
        if "not approval, production acceptance, host equivalence, or business adequacy" not in rationale:
            problems.append("R7 rationale does not carry the required formalized-row boundary")

        r10_idx = r10_indices[0]
        frozen_r10 = frozen_rows[r10_idx] if len(frozen_rows) > r10_idx and isinstance(frozen_rows[r10_idx], dict) else {}
        current_r10 = current_rows[r10_idx]
        if frozen_r10.get("status") != "unformalized" or current_r10.get("status") != "formalized":
            problems.append(f"R10 transition {frozen_r10.get('status')!r} -> {current_r10.get('status')!r} is not exactly unformalized -> formalized")
        try:
            candidate = load_json(fixture / "r10_formalization_candidate.json")
            proposed_links = ((candidate.get("proposed_traceability_row") or {}).get("linked_clauses") or [])
        except (OSError, json.JSONDecodeError, AttributeError, TypeError):
            proposed_links = []
        if current_r10.get("linked_clauses") != proposed_links or not proposed_links:
            problems.append("R10 live linked clauses do not exactly match the digest-pinned formalization candidate")
        rationale = str(current_r10.get("rationale", ""))
        if "not approval, production acceptance, host equivalence" not in rationale or "business adequacy" not in rationale:
            problems.append("R10 rationale does not carry the required formalized-row boundary")

    if problems:
        shape_prefixes = (
            "live traceability provenance malformed",
            "live traceability requirements rows malformed",
            "frozen traceability requirements rows malformed",
            "REQ-R11 row not exactly once",
            "REQ-R7 row not exactly once",
            "REQ-R10 row not exactly once",
        )
        shape_first = [problem for problem in problems if problem.startswith(shape_prefixes)]
        hidden_first = [problem for problem in problems if problem.startswith("hidden post-epoch edits")]
        ordered = shape_first + hidden_first + [problem for problem in problems if problem not in shape_first and problem not in hidden_first]
        return {"name": name, "edge_class": edge_class, "status": "failed", "detail": "; ".join(ordered)[:500]}
    later_accepts = " plus the recorded accepts without formalization" if _hl.sha256(live_after).hexdigest() != after_digest else ""
    return {"name": name, "edge_class": edge_class, "status": "established",
            "detail": f"post-epoch divergence is exactly the recorded R11 narrow_domain decision application and disclosed R7/R10 formalization applications{later_accepts} — no hidden edits; internal consistency only, never approval/correctness/adequacy"}


def validate_r7_formalization_candidate(root: Path) -> dict:
    """Consumer re-check of the R7 formalization candidate and application.

    The evidence chain is checked read-only: exact clause/digest binding,
    disclosed before/after bytes, scoped validation support and, when a
    verifier binary is available, certificate re-checking. It never applies a
    live row-state transition and never upgrades the result to approval, host
    equivalence, or production acceptance.
    """
    name = "r7_formalization_candidate_validation"
    edge_class = "finite_observation"
    checker_path = root / "scripts" / "check_ymd2ord_r7_formalization_candidate.py"
    if not checker_path.is_file():
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "candidate consumer checker missing"}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("ymd2ord_r7_candidate_checker", checker_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        problems = module.validate_candidate(root)
    except (OSError, ImportError, AttributeError, AssertionError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": f"candidate validation could not run: {type(exc).__name__}"}
    if problems:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "; ".join(problems)[:500]}
    binary = find_mumei(root)
    certificate = "certificate not reran — no mumei binary available"
    if binary is not None:
        ok, detail = module.recheck_certificate(root, binary)
        certificate = detail
        if not ok:
            return {"name": name, "edge_class": edge_class, "status": "failed", "detail": detail}
    return {
        "name": name,
        "edge_class": edge_class,
        "status": "established",
        "detail": "candidate digest/clause/packet bindings validated; " + certificate + "; candidate and disclosed application evidence only, never approval or host equivalence",
    }


def validate_r10_formalization_application(root: Path) -> dict:
    """Consumer re-check of the R10 formalization candidate and application."""
    name = "r10_formalization_application_validation"
    edge_class = "finite_observation"
    checker_path = root / "scripts" / "check_ymd2ord_r10_formalization_application.py"
    if not checker_path.is_file():
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "application consumer checker missing"}
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("ymd2ord_r10_application_checker", checker_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
        problems = module.validate_application(root)
    except (OSError, ImportError, AttributeError, AssertionError) as exc:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": f"application validation could not run: {type(exc).__name__}"}
    if problems:
        return {"name": name, "edge_class": edge_class, "status": "failed",
                "detail": "; ".join(problems)[:500]}
    binary = find_mumei(root)
    certificate = "certificate not reran — no mumei binary available"
    if binary is not None:
        ok, detail = module.candidate_checker.recheck_certificate(root, binary)
        certificate = detail
        if not ok:
            return {"name": name, "edge_class": edge_class, "status": "failed", "detail": detail}
    return {
        "name": name,
        "edge_class": edge_class,
        "status": "established",
        "detail": "candidate/application digest and exact-clause bindings validated; " + certificate + "; internal consistency only, never approval or host equivalence",
    }


def verify_certificate(root: Path) -> dict:
    """Consumer re-check of the pinned proof certificate: structural integrity
    plus, when a binary is available, independent regeneration whose semantic
    content (atom coverage and all_verified) must match — certificate bytes
    carry timestamps, so byte-identity is neither expected nor required."""
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    cert_path = fixture / "mumei" / "ymd2ord.proof.json"
    try:
        cert = load_json(cert_path)
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": "proof_certificate", "edge_class": "finite_observation", "status": "failed",
                "detail": f"certificate unreadable: {exc}"}
    problems = []
    if cert.get("all_verified") is not True:
        problems.append("all_verified is not true")
    if sorted(a.get("name") for a in cert.get("atoms", [])) != ["days_before_month", "is_leap_year", "ymd2ord_epoch_day"]:
        problems.append("certificate atom coverage mismatch")
    if not cert.get("certificate_hash"):
        problems.append("certificate_hash missing")
    binary = find_mumei(root)
    regenerated = "not reran — no mumei binary available"
    if binary is not None:
        target = fixture / "mumei" / "ymd2ord.mm"
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "ymd2ord.mm"
            work.write_bytes(target.read_bytes())
            proc = subprocess.run([binary, "verify", str(work), "--proof-cert", "--json"],
                                  cwd=tmp, text=True, capture_output=True, check=False, timeout=120)
            regen_path = Path(tmp) / "ymd2ord.proof.json"
            if proc.returncode != 0 or not regen_path.is_file():
                problems.append("consumer certificate regeneration failed")
            else:
                try:
                    regen = load_json(regen_path)
                    if regen.get("all_verified") is not True:
                        problems.append("regenerated certificate not all_verified")
                    if sorted(a.get("name") for a in regen.get("atoms", [])) != sorted(a.get("name") for a in cert.get("atoms", [])):
                        problems.append("regenerated atom coverage differs from pinned certificate")
                    regenerated = "consumer regenerated the certificate and compared atom coverage and verification outcome"
                except json.JSONDecodeError:
                    problems.append("regenerated certificate unreadable")
    return {
        "name": "proof_certificate",
        "edge_class": "finite_observation",
        "status": "failed" if problems else "established",
        "detail": ("; ".join(problems)) if problems else f"pinned certificate structure valid; {regenerated}",
    }


def verify_vacuity_witnesses(root: Path) -> dict:
    """Consumer re-evaluation of the vacuity witness mirrors — the consumer
    recomputes requires-clause satisfaction and body evaluations independently
    of the producer checker."""
    fixture = root / "scenarios" / "real_migration_ymd2ord"
    try:
        vacuity = load_json(fixture / "vacuity_witnesses.json")
    except (OSError, json.JSONDecodeError) as exc:
        return {"name": "vacuity_witnesses", "edge_class": "finite_observation", "status": "failed",
                "detail": f"vacuity artifact unreadable: {exc}"}

    def is_leap(y):
        return y % 4 == 0 and (y % 100 != 0 or y % 400 == 0)

    def host(y, m, d):
        yy = y - 1
        dbm = (-1, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)[m]
        return yy * 365 + yy // 4 - yy // 100 + yy // 400 + 1 - 719163 + dbm + int(m > 2 and is_leap(y)) + d - 1

    problems = []
    atoms = {a.get("name"): a for a in vacuity.get("atoms", [])}
    if set(atoms) != {"is_leap_year", "days_before_month", "ymd2ord_epoch_day"}:
        problems.append("vacuity witnesses must cover exactly the three contract atoms")
    for name, atom in atoms.items():
        w = atom.get("requires_witness", {})
        if name == "is_leap_year":
            y = w.get("year")
            if not (isinstance(y, int) and 1970 <= y <= 9999):
                problems.append(f"{name}: witness violates requires mirror")
            elif atom.get("body_evaluation") != (1 if is_leap(y) else 0):
                problems.append(f"{name}: body evaluation mismatch")
        elif name == "days_before_month":
            m = w.get("month")
            if not (isinstance(m, int) and 1 <= m <= 12):
                problems.append(f"{name}: witness violates requires mirror")
            elif atom.get("body_evaluation") != (-1, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334)[m]:
                problems.append(f"{name}: body evaluation mismatch")
        elif name == "ymd2ord_epoch_day":
            y, m, d = w.get("year"), w.get("month"), w.get("day")
            valid = (isinstance(y, int) and isinstance(m, int) and isinstance(d, int)
                     and 1970 <= y <= 9999 and 1 <= m <= 12 and d >= 1
                     and (m in (1, 3, 5, 7, 8, 10, 12) and d <= 31
                          or m in (4, 6, 9, 11) and d <= 30
                          or m == 2 and (d <= 28 or (d == 29 and is_leap(y)))))
            if not valid:
                problems.append(f"{name}: witness violates requires mirror")
            elif atom.get("body_evaluation") != host(y, m, d):
                problems.append(f"{name}: body evaluation mismatch")
    return {
        "name": "vacuity_witnesses",
        "edge_class": "finite_observation",
        "status": "failed" if problems else "established",
        "detail": ("; ".join(problems)) if problems else
        "consumer independently re-evaluated every requires witness against its own mirror of the contract requires clauses and recomputed body evaluations",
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

    chain_extension = validate_decision_chain_extension(root)
    if chain_extension["status"] == "failed":
        errors.append("decision-application chain-extension validation failed")

    r7_candidate = validate_r7_formalization_candidate(root)
    if r7_candidate["status"] == "failed":
        errors.append("R7 formalization-candidate re-check failed")

    r10_application = validate_r10_formalization_application(root)
    if r10_application["status"] == "failed":
        errors.append("R10 formalization-application re-check failed")

    certificate = verify_certificate(root)
    if certificate["status"] == "failed":
        errors.append("consumer proof-certificate re-check failed")

    vacuity = verify_vacuity_witnesses(root)
    if vacuity["status"] == "failed":
        errors.append("consumer vacuity-witness re-check failed")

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
            "detail": "the contract deliberately excludes invalid dates rather than claiming host behavior for them",
        },
    ]
    edges = artifact_results + [fixture_check, verification, mutations, agent_quality, refinement, chain_extension, r7_candidate, r10_application, certificate, vacuity]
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
