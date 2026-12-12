#!/usr/bin/env python3
"""Assemble an additive execution-log chain artifact for iteration-2 rounds.

Post-hoc assembly notice: this script normalizes linkage that already exists
across generation_evidence.json, measurement_manifest.json, freeze_handoff.json
and report rows into a single machine-checkable chain-of-custody artifact. It
never rewrites historical outputs and never fabricates uncaptured data: fields
that were never recorded (LLM request/response ids, per-event timestamps) are
emitted as explicit null/absent markers so consumer validation can distinguish
"verified linkage" from "not captured at origin".

Per consumer-pilot docs/analysis/2026-12-06-links-not-established-decomposition.md,
additive evidence must reference original artifact digests -- every entry here
carries the digest recorded at origin, and optionally re-verifies it against
in-git bytes when available.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import evidence_containment as ec  # noqa: E402

SCHEMA = "mumei-demo.execution-log-chain/v0"


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve(round_dir: Path, ref: str):
    """Resolve an artifact:// reference or relative path inside the round dir."""
    if not ref:
        return None
    rel = ref.replace("artifact://", "")
    p = round_dir / rel
    return p if p.exists() else None


def assemble_round(round_dir: Path, verify_bytes: bool) -> dict:
    events = []
    warnings = []

    def emit(event_type, actor, refs, extra=None):
        row = {
            "event_seq": len(events) + 1,
            "event_type": event_type,
            "actor": actor,
            "timestamp": None,
            "timestamp_status": "not_captured_at_origin",
            "references": [],
        }
        for ref in refs or []:
            entry = dict(ref)
            if verify_bytes and entry.get("artifact_sha256"):
                p = resolve(round_dir, entry.get("artifact_reference", ""))
                if p is not None:
                    actual = sha256_file(p)
                    entry["byte_reverification"] = "match" if actual == entry["artifact_sha256"] else "MISMATCH"
                else:
                    entry["byte_reverification"] = "bytes_absent_from_round_dir"
            row["references"].append(entry)
        if extra:
            row.update(extra)
        events.append(row)

    gen_path = round_dir / "generation_evidence.json"
    meas_path = round_dir / "measurement_manifest.json"
    freeze_path = round_dir / "freeze_handoff.json"

    freeze = json.loads(freeze_path.read_text()) if freeze_path.exists() else None
    if freeze:
        emit("freeze_handoff", freeze.get("provenance_class"), [{
            "artifact_reference": freeze.get("manifest_reference"),
            "artifact_sha256": freeze.get("manifest_digest"),
        }], {"policy_id": freeze.get("policy_id")})
    else:
        warnings.append("freeze_handoff.json absent")

    gen = json.loads(gen_path.read_text()) if gen_path.exists() else None
    chain_rows = []
    if gen:
        comp = gen.get("completion_declaration") or {}
        actor = comp.get("actor_identity")
        emit("generation_completion", actor, [], {
            "declared_timestamp": comp.get("declared_timestamp"),
            "timestamp_status": "producer_declared",
            "candidate_manifest_digest": comp.get("candidate_manifest_digest"),
        })
        for entry in gen.get("row_artifact_chain") or []:
            chain_rows.append(entry)
            emit("generation_row_chain", actor, [
                {"artifact_reference": entry.get("prompt_reference"), "artifact_sha256": entry.get("prompt_sha256"), "role": "prompt"},
                {"artifact_reference": entry.get("draft_reference"), "artifact_sha256": entry.get("draft_sha256"), "role": "draft"},
                {"artifact_reference": entry.get("candidate_reference"), "artifact_sha256": entry.get("candidate_sha256"), "role": "candidate"},
            ], {
                "cohort_key": entry.get("cohort_key"),
                "llm_request_id": None,
                "llm_request_id_status": "never_captured_unrecoverable",
            })

    meas = json.loads(meas_path.read_text()) if meas_path.exists() else None
    if meas:
        mactor = meas.get("actor_identity")
        comp = meas.get("completion_declaration")
        comp_ts = comp.get("declared_timestamp") if isinstance(comp, dict) else None
        emit("measurement_completion", mactor, [], {
            "declared_timestamp": comp_ts or meas.get("declared_timestamp"),
            "timestamp_status": "producer_declared",
            "executor_identity": meas.get("executor_identity"),
        })
        for entry in meas.get("artifact_access_log") or []:
            emit("measurement_artifact_access", entry.get("script_identity") or mactor, [{
                "artifact_reference": entry.get("artifact_reference"),
                "artifact_sha256": entry.get("artifact_sha256"),
            }], {"access_phase": entry.get("access_phase"), "cohort_scope": entry.get("cohort_scope")})
    else:
        warnings.append("measurement_manifest.json absent")

    # closure: candidate digests from generation must appear in measurement access
    gen_candidate_digests = {r.get("candidate_sha256") for r in chain_rows if r.get("candidate_sha256")}
    meas_digests = set()
    if meas:
        for entry in meas.get("artifact_access_log") or []:
            if entry.get("artifact_sha256"):
                meas_digests.add(entry["artifact_sha256"])
    closure_rows = []
    for digest in sorted(gen_candidate_digests):
        closure_rows.append({
            "candidate_sha256": digest,
            "referenced_in_measurement_access": digest in meas_digests,
        })
    closure_hits = sum(1 for r in closure_rows if r["referenced_in_measurement_access"])

    return {
        "schema": SCHEMA,
        "round": round_dir.name,
        "assembly_notice": "post-hoc additive assembly — normalizes pre-existing artifact references; never rewrites history; fields never captured at origin are explicit null/absent markers",
        "boundary": "chain-of-custody linkage evidence only — not correctness, measurement truth, approval, or semantic-equivalence evidence",
        "events": events,
        "generation_to_measurement_closure": {
            "candidate_digests_total": len(closure_rows),
            "referenced_in_measurement": closure_hits,
            "rows": closure_rows,
            "note": "closure is at candidate-manifest granularity when measurement access logs reference the manifest rather than per-row candidates; per-row absence here does not alone prove chain breakage — see event references",
        },
        "warnings": warnings,
        "summary": {
            "events_total": len(events),
            "byte_reverification_mismatches": sum(1 for e in events for r in e["references"] if r.get("byte_reverification") == "MISMATCH"),
            "byte_reverification_absent": sum(1 for e in events for r in e["references"] if r.get("byte_reverification") == "bytes_absent_from_round_dir"),
        },
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Assemble additive execution-log chain artifact for iteration-2 rounds")
    parser.add_argument("--round", required=True, help="evidence/iteration2/roundN directory")
    parser.add_argument("--out", required=True)
    parser.add_argument("--verify-bytes", action="store_true")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    round_dir = Path(args.round)
    result = assemble_round(round_dir, args.verify_bytes)
    out = Path(args.out)
    ec.write_bytes_once_or_identical(out, json.dumps(result, indent=2).encode("utf-8"))
    s = result["summary"]
    print(json.dumps({"round": result["round"], **s, "closure": {k: v for k, v in result["generation_to_measurement_closure"].items() if k != "rows"}}))
    return 1 if s["byte_reverification_mismatches"] else 0


if __name__ == "__main__":
    sys.exit(main())
