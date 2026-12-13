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


def _strict_object_pairs(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate object key {key!r}")
        obj[key] = value
    return obj


def _reject_nonfinite_constant(value):
    raise ValueError(f"non-finite JSON constant {value!r}")


def _strict_float(value):
    parsed = float(value)
    if not (parsed == parsed and parsed not in (float("inf"), float("-inf"))):
        raise ValueError(f"JSON float {value!r} overflows to non-finite")
    return parsed


def strict_json_loads_bytes(raw: bytes, label: str):
    """Strict JSON input: UTF-8, no duplicate keys, no NaN/Infinity literals,
    no float overflow to non-finite. Raises ValueError on any violation."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label}: invalid UTF-8") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_strict_object_pairs,
            parse_constant=_reject_nonfinite_constant,
            parse_float=_strict_float,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label}: malformed JSON: {exc}") from exc


def load_top_object(path: Path, label: str, warnings: list):
    """Strict-parse a top-level evidence file into a dict, or degrade fail-closed.

    Absent, containment-refused, unreadable, malformed/non-strict JSON,
    non-object, or empty-object top-level values never raise: each produces
    an explicit distinguishing warning and returns None so the file's events
    are omitted. A present-but-malformed file is never misreported as
    absent, and a broken symlink is contamination — never absence.

    Read closure runs before any byte is read: a symlink final component or
    symlinked parent, a non-regular file (FIFO/socket/device — which could
    otherwise block the read indefinitely), or an unstat-able path is
    refused with zero bytes read. A present-but-empty object ``{}`` carries
    no usable declarations, so emitting completion/handoff events from it
    would fabricate provenance semantics the producer never declared; it is
    degraded with an explicit warning instead.
    """
    problem = ec.read_source_problem(path)
    if problem is not None:
        if problem.startswith("missing:"):
            warnings.append(f"{label} absent")
        else:
            warnings.append(f"{label} read refused — containment closure, zero bytes read — events omitted ({problem})")
        return None
    try:
        raw = path.read_bytes()
    except OSError:
        warnings.append(f"{label} unreadable — events omitted")
        return None
    try:
        parsed = strict_json_loads_bytes(raw, label)
    except ValueError as exc:
        warnings.append(f"{label} is not valid strict json — events omitted ({exc})")
        return None
    if not isinstance(parsed, dict):
        warnings.append(f"{label} top-level is not an object — events omitted")
        return None
    if not parsed:
        warnings.append(f"{label} is present but empty — no usable declarations; events omitted")
        return None
    return parsed


def resolve(round_dir: Path, ref: str):
    """Classify an artifact reference for byte reverification under containment.

    Returns ``(path, None)`` when the reference resolves to a contained
    regular file safe to read, ``(None, "absent")`` when it is contained but
    missing (ordinary absent-bytes semantics), and ``(None, "rejected")``
    when the reference fails closed-read containment — a traversal or
    absolute escape, a non-strict relpath, a symlink target or symlinked
    parent component, or a non-regular file. In the rejected case zero bytes
    are read: the reference is refused before any filesystem read.

    ``artifact://`` is stripped as a leading URI scheme prefix only; embedded
    occurrences remain part of the path and are then rejected as non-strict
    relpaths.
    """
    if ref is None or ref == "":
        return None, "absent"
    if not isinstance(ref, str):
        return None, "rejected"
    rel = ref[len("artifact://"):] if ref.startswith("artifact://") else ref
    if ec.strict_relpath(rel) is None:
        return None, "rejected"
    # The round directory is caller-specified trusted input, so its own path
    # is canonicalized once; containment closure applies to reference
    # components inside it. Resolving first also keeps the canonical
    # symlink-free ancestor chain, so read_source_problem's parent walk
    # cannot false-positive on a legitimately symlinked invocation path.
    target = round_dir.resolve() / rel
    problem = ec.read_source_problem(target)
    if problem is None:
        return target, None
    if problem.startswith("missing:"):
        return None, "absent"
    return None, "rejected"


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
            # Presence-based digest semantics: an absent or null artifact_sha256
            # emits no byte_reverification key at all (ordinary not-recorded
            # semantics). A present non-null value that is not a non-empty
            # string is malformed input — never silently omitted; it degrades
            # to an explicit marker so the artifact distinguishes "nothing was
            # recorded" from "something unverifiable was recorded". Only a
            # non-empty string participates in byte reverification.
            if verify_bytes and "artifact_sha256" in entry and entry["artifact_sha256"] is not None:
                digest_value = entry["artifact_sha256"]
                if not isinstance(digest_value, str) or digest_value == "":
                    entry["byte_reverification"] = "digest_invalid_not_verified"
                else:
                    p, status = resolve(round_dir, entry.get("artifact_reference", ""))
                    if p is not None:
                        actual = sha256_file(p)
                        entry["byte_reverification"] = "match" if actual == digest_value else "MISMATCH"
                    elif status == "rejected":
                        entry["byte_reverification"] = "reference_containment_rejected"
                    else:
                        entry["byte_reverification"] = "bytes_absent_from_round_dir"
            row["references"].append(entry)
        if extra:
            row.update(extra)
        events.append(row)

    # The round directory is caller-specified trusted input, so its own path
    # is canonicalized once (same as resolve()); containment closure then
    # applies to the evidence files inside it without false positives from a
    # legitimately symlinked invocation path.
    round_root = round_dir.resolve()
    gen_path = round_root / "generation_evidence.json"
    meas_path = round_root / "measurement_manifest.json"
    freeze_path = round_root / "freeze_handoff.json"

    freeze = load_top_object(freeze_path, "freeze_handoff.json", warnings)
    if freeze is not None:
        emit("freeze_handoff", freeze.get("provenance_class"), [{
            "artifact_reference": freeze.get("manifest_reference"),
            "artifact_sha256": freeze.get("manifest_digest"),
        }], {"policy_id": freeze.get("policy_id")})

    gen = load_top_object(gen_path, "generation_evidence.json", warnings)
    chain_rows = []
    if gen is not None:
        comp = gen.get("completion_declaration")
        if comp and not isinstance(comp, dict):
            warnings.append("generation_evidence.json completion_declaration is not an object — declaration degraded to null fields")
            comp = {}
        comp = comp if isinstance(comp, dict) else {}
        actor = comp.get("actor_identity")
        emit("generation_completion", actor, [], {
            "declared_timestamp": comp.get("declared_timestamp"),
            "timestamp_status": "producer_declared",
            "candidate_manifest_digest": comp.get("candidate_manifest_digest"),
        })
        raw_chain = gen.get("row_artifact_chain")
        if raw_chain and not isinstance(raw_chain, list):
            warnings.append("generation_evidence.json row_artifact_chain is not a list — row chain events omitted")
            raw_chain = []
        for entry in raw_chain or []:
            if not isinstance(entry, dict):
                warnings.append("generation_evidence.json row_artifact_chain entry is not an object — entry omitted")
                continue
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

    meas = load_top_object(meas_path, "measurement_manifest.json", warnings)
    if meas is not None:
        mactor = meas.get("actor_identity")
        comp = meas.get("completion_declaration")
        comp_malformed = bool(comp) and not isinstance(comp, dict)
        if comp_malformed:
            warnings.append("measurement_manifest.json completion_declaration is not an object — declaration degraded to null fields")
        if isinstance(comp, dict):
            declared_ts = comp.get("declared_timestamp")
        elif comp_malformed:
            # A malformed declaration degrades exactly as its warning says —
            # null fields. Falling back to the top-level timestamp here would
            # silently re-attribute a different field's value to the degraded
            # declaration.
            declared_ts = None
        else:
            # No declaration object at all (absent, null, or other falsy
            # value): the top-level declared_timestamp is a real producer
            # field of the legacy layout and copies truthfully.
            declared_ts = meas.get("declared_timestamp")
        emit("measurement_completion", mactor, [], {
            "declared_timestamp": declared_ts,
            "timestamp_status": "producer_declared",
            "executor_identity": meas.get("executor_identity"),
        })
        raw_access = meas.get("artifact_access_log")
        if raw_access and not isinstance(raw_access, list):
            warnings.append("measurement_manifest.json artifact_access_log is not a list — access events omitted")
            raw_access = []
        for entry in raw_access or []:
            if not isinstance(entry, dict):
                warnings.append("measurement_manifest.json artifact_access_log entry is not an object — entry omitted")
                continue
            # Presence semantics: a recorded script_identity copies verbatim
            # (any JSON type, consistent with the actor copy contract); only
            # an absent or null value falls back to the manifest actor.
            access_actor = entry["script_identity"] if entry.get("script_identity") is not None else mactor
            emit("measurement_artifact_access", access_actor, [{
                "artifact_reference": entry.get("artifact_reference"),
                "artifact_sha256": entry.get("artifact_sha256"),
            }], {"access_phase": entry.get("access_phase"), "cohort_scope": entry.get("cohort_scope")})

    # closure: candidate digests from generation must appear in measurement access.
    # Only non-empty strings participate: a null or absent digest is simply
    # not recorded (silent, ordinary semantics), while a present non-null
    # non-string or empty-string digest is malformed input — it is excluded
    # with an explicit warning and can never contribute to closure success.
    # Type validation ahead of set membership and sorted() closure ordering
    # keeps unhashable or mixed-type digests from crashing the assembly.
    gen_candidate_digests = set()
    for r in chain_rows:
        digest = r.get("candidate_sha256")
        if digest is None:
            continue
        if not isinstance(digest, str) or digest == "":
            warnings.append("generation_evidence.json row_artifact_chain entry candidate_sha256 is not a non-empty string — excluded from closure")
            continue
        gen_candidate_digests.add(digest)
    meas_digests = set()
    if meas is not None:
        closure_access = meas.get("artifact_access_log")
        if isinstance(closure_access, list):
            for entry in closure_access:
                if not isinstance(entry, dict):
                    continue
                access_digest = entry.get("artifact_sha256")
                if access_digest is None:
                    continue
                if not isinstance(access_digest, str) or access_digest == "":
                    warnings.append("measurement_manifest.json artifact_access_log entry artifact_sha256 is not a non-empty string — excluded from closure")
                    continue
                meas_digests.add(access_digest)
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
