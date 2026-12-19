"""Intent traceability artifact builder/validator — mumei-demo.intent-traceability/v0.

A read-only digest-bound artifact making the golden path walkable: requirement
row -> linked spec atoms/clauses -> validation evidence -> decision packet refs
-> formalization state -> unformalized remainder. Built EXCLUSIVELY from
existing lane artifacts (requirements.json, agent_traceability.json, the
reqlinked spec-validation document set, readiness_report.json, decision packets).
Nothing is fabricated: when a source is absent or a link is missing the row
says so explicitly, and any contradiction between sources fails closed.

This artifact is never approval, correctness, production or business adequacy,
or semantic-equivalence evidence. machine_status mirrors requirements.json
exactly — it is a machine classification state, never a human or business
decision status. Decision packet references are digest refs only; a packet's
existence is never a decision.

The builder never writes into the lane it reads: output outside the lane is
enforced. Generated artifacts must never be hand-edited — regenerate instead.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SCHEMA = "mumei-demo.intent-traceability/v0"
ROOT = Path(__file__).resolve().parents[1]

# canonical remainder buckets. rows whose exact machine status falls outside
# the canonical vocabulary are not silently reclassified — they land in
# not_established with their exact status preserved on the row.
CANONICAL_STATUSES = {"formalized", "unformalized", "rejected", "needs_review"}

BOUNDARY = (
    "intent traceability linkage evidence only — a digest-bound reconstruction of existing lane artifacts. "
    "Never approval, correctness, production or business adequacy, semantic equivalence, or coverage evidence. "
    "machine_status mirrors requirements.json exactly and is a machine classification state, never a human or "
    "business decision. A decision packet reference is a digest ref to exact bytes; the packet's existence is "
    "never a decision, and a decision is never approval or correctness evidence. Unformalized remainder is "
    "enumerated, never hidden — this artifact must never be read as 100% coverage."
)


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _load_json(path: Path) -> tuple[dict | list | None, str | None]:
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"{type(exc).__name__}"


def find_reqlinked_validations(lane_dir: Path) -> tuple[list[Path], str | None]:
    """Return the reqlinked validation shards for one lane.

    A single document remains the common case. Multiple documents are allowed
    only when build_rows proves that they are machine-readably scoped and
    disjoint; overlapping or undeclared coverage stays ambiguous and fails
    closed rather than being guessed.
    """
    candidates = sorted(lane_dir.glob("spec_validation*_reqlinked.json"))
    if not candidates:
        return [], "no reqlinked spec-validation document — validation linkage degrades to not_established, never fabricated"
    return candidates, None


def build_rows(lane_dir: Path) -> tuple[list[dict], dict, list[str]]:
    """Build the row entries. Returns (rows, inputs, problems). Contradictions
    between sources are problems — the caller fails closed on any problem."""
    problems: list[str] = []
    inputs: dict[str, str] = {}

    reqs_path = lane_dir / "requirements.json"
    reqs_doc, err = _load_json(reqs_path)
    if reqs_doc is None:
        return [], {}, [f"requirements.json unreadable: {err}"]
    inputs["requirements.json"] = _sha256(reqs_path.read_bytes())

    trace_path = lane_dir / "agent_traceability.json"
    trace_doc, err = _load_json(trace_path)
    if trace_doc is None:
        return [], {}, [f"agent_traceability.json unreadable: {err}"]
    inputs["agent_traceability.json"] = _sha256(trace_path.read_bytes())
    trace_entries = {}
    for entry in trace_doc.get("requirements", []):
        rid = entry.get("requirement_id")
        if rid in trace_entries:
            problems.append(f"duplicate traceability requirement_id {rid!r} — ambiguous linkage, fail closed")
            continue
        trace_entries[rid] = entry

    validation_paths, validation_note = find_reqlinked_validations(lane_dir)
    validation_entries: dict = {}
    validation_available = bool(validation_paths)
    multiple = len(validation_paths) > 1
    disclosed_supplementary = {"spec_validation_r7_adjacent_reqlinked.json"} if lane_dir.name == "real_migration_ymd2ord" else set()
    if multiple:
        primary_names = [path.name for path in validation_paths if path.name not in disclosed_supplementary]
        if len(primary_names) != 1:
            problems.append(
                f"multiple reqlinked validation documents include primary/undisclosed artifacts {primary_names} — ambiguous source, fail closed"
            )
    for validation_path in validation_paths:
        val_doc, err = _load_json(validation_path)
        if val_doc is None:
            problems.append(f"{validation_path.name} unreadable: {err} — validation evidence undecidable, fail closed")
            continue
        inputs[validation_path.name] = _sha256(validation_path.read_bytes())
        if multiple:
            scope = (((val_doc.get("validation_provenance") or {}).get("inputs") or {}).get("traceability_scope") or {})
            if scope.get("kind") != "atom_subset_matching_validation_input":
                problems.append(
                    f"multiple reqlinked validation documents include {validation_path.name} without machine-readable atom-subset scope — ambiguous source, fail closed"
                )
        for entry in val_doc.get("requirements", []):
            req_id = entry.get("requirement_id")
            if req_id in validation_entries:
                problems.append(
                    f"multiple reqlinked validation documents overlap requirement coverage for {req_id!r} — ambiguous source, fail closed"
                )
                continue
            validation_entries[req_id] = entry

    readiness_path = lane_dir / "readiness_report.json"
    if readiness_path.is_file():
        inputs["readiness_report.json"] = _sha256(readiness_path.read_bytes())
    else:
        problems.append("readiness_report.json absent — the readiness edge of the chain cannot be digest-bound, fail closed")

    packet_dir = lane_dir / "decision_packets"
    packets = {p.stem: p for p in sorted(packet_dir.glob("*.json"))} if packet_dir.is_dir() else {}

    rows: list[dict] = []
    seen_rows: set[str] = set()
    for req in reqs_doc.get("requirements", []):
        row_id = req.get("id")
        if not isinstance(row_id, str) or not row_id:
            problems.append("requirements.json row without a string id — malformed source, fail closed")
            continue
        if row_id in seen_rows:
            problems.append(f"duplicate requirement row {row_id!r} — ambiguous source, fail closed")
            continue
        seen_rows.add(row_id)
        machine_status = req.get("status")
        if machine_status in CANONICAL_STATUSES:
            bucket = machine_status
        else:
            bucket = "not_established"

        trace_id = f"REQ-{row_id}"
        trace_entry = trace_entries.get(trace_id)
        linked_clauses: list = []
        trace_state = None
        if trace_entry is not None:
            trace_state = trace_entry.get("status")
            if trace_state != machine_status:
                problems.append(
                    f"row {row_id}: traceability status {trace_state!r} contradicts requirements.json status "
                    f"{machine_status!r} — sources disagree, fail closed"
                )
            linked_clauses = trace_entry.get("linked_clauses", [])

        val_entry = validation_entries.get(trace_id) if validation_available else None
        validation_block: dict
        if not validation_available:
            validation_block = {"status": "not_established", "reason": validation_note or "validation document absent"}
        elif val_entry is None:
            validation_block = {"status": "not_established", "reason": "no validation entry for this requirement — absence is honest, never fabricated"}
        else:
            atoms = val_entry.get("linked_atoms", [])
            clause_atoms = sorted({c.get("atom") for c in linked_clauses if isinstance(c, dict) and c.get("atom")})
            if atoms and clause_atoms and sorted(atoms) != clause_atoms:
                problems.append(
                    f"row {row_id}: validation linked_atoms {sorted(atoms)} contradict traceability clause atoms "
                    f"{clause_atoms} — sources disagree, fail closed"
                )
            validation_block = {
                "status": "established",
                "linked_atoms": atoms,
                "validation_rollup": val_entry.get("validation_rollup"),
                "traceability_status": val_entry.get("traceability_status"),
                "note": "finite machine validation state only — never correctness or adequacy evidence",
            }

        packet = packets.get(row_id)
        decision_block = {
            "packet_present": packet is not None,
            "packet_sha256": _sha256(packet.read_bytes()) if packet is not None else None,
            "note": "digest ref to exact packet bytes — a packet's existence is never a decision and never approval evidence",
        }

        rows.append({
            "requirement_id": row_id,
            "traceability_requirement_id": trace_id if trace_entry is not None else None,
            "traceability_link": "established" if trace_entry is not None else "not_established",
            "machine_status": machine_status,
            "remainder_classification": bucket,
            "linked_clauses": linked_clauses,
            "validation": validation_block,
            "decision": decision_block,
        })

    return rows, inputs, problems


def build(lane: str) -> dict:
    lane_dir = ROOT / "scenarios" / lane
    if not lane_dir.is_dir():
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"lane {lane!r} not found"]}
    rows, inputs, problems = build_rows(lane_dir)
    if problems:
        return {"schema": SCHEMA, "status": "not_established", "problems": problems}

    remainder_rows = [r for r in rows if r["remainder_classification"] in {"unformalized", "needs_review", "not_established"}]
    by_status: dict[str, list[str]] = {}
    for r in rows:
        by_status.setdefault(r["remainder_classification"], []).append(r["requirement_id"])
    total = len(rows)
    formalized = len(by_status.get("formalized", []))
    artifact = {
        "schema": SCHEMA,
        "status": "established",
        "lane": lane,
        "boundary": BOUNDARY,
        "inputs": {k: {"sha256": v} for k, v in sorted(inputs.items())},
        "rows": rows,
        "unformalized_remainder": {
            "open_rows": sorted(r["requirement_id"] for r in remainder_rows),
            "count": len(remainder_rows),
            "by_classification": {k: sorted(v) for k, v in sorted(by_status.items())},
            "note": (
                "the unformalized remainder is enumerated, never hidden. formalized rows are machine-formalized "
                "states only — never approval, correctness, or adequacy. Coverage ratios must never be computed "
                "from this artifact as adequacy evidence."
            ),
        },
        "coverage_honesty": {
            "formalized_rows": formalized,
            "total_rows": total,
            "note": f"{formalized}/{total} rows machine-formalized — a ratio of machine states only; never a coverage, adequacy, or completeness claim",
        },
    }
    return artifact


def validate_artifact(artifact: object, lane: str) -> list[str]:
    """Independent re-validation: shape, consistency, and exact agreement with a
    fresh rebuild from current lane bytes. Returns problems; empty means valid."""
    problems: list[str] = []
    if not isinstance(artifact, dict):
        return ["artifact top level is not an object — malformed shapes fail closed"]
    if artifact.get("schema") != SCHEMA:
        problems.append(f"schema {artifact.get('schema')!r} — must be exactly {SCHEMA!r}")
    if artifact.get("status") != "established":
        problems.append(f"status {artifact.get('status')!r} — a not_established artifact is not valid linkage evidence")
        return problems
    required = {"lane", "boundary", "inputs", "rows", "unformalized_remainder", "coverage_honesty"}
    missing = required - set(artifact)
    if missing:
        problems.append(f"missing required keys {sorted(missing)} — fail closed")
        return problems
    if artifact.get("lane") != lane:
        problems.append(f"lane {artifact.get('lane')!r} does not match requested lane {lane!r}")

    lane_dir = ROOT / "scenarios" / lane
    # input digests must match current artifact bytes exactly
    for name, entry in sorted((artifact.get("inputs") or {}).items()):
        path = lane_dir / name
        if not path.is_file():
            problems.append(f"input {name!r} pinned but absent in lane — stale or fabricated pinning, fail closed")
            continue
        actual = _sha256(path.read_bytes())
        if not isinstance(entry, dict) or entry.get("sha256") != actual:
            problems.append(f"input {name!r} digest mismatch — the artifact does not describe current lane bytes, fail closed")

    # remainder must never be empty-omitted: classifications must be complete and exact
    rows = artifact.get("rows")
    if not isinstance(rows, list) or not rows:
        problems.append("rows missing or empty — an artifact without rows is never linkage evidence")
        return problems
    remainder = artifact.get("unformalized_remainder") or {}
    classified = set()
    for row_id, row in ((r.get("requirement_id"), r) for r in rows if isinstance(r, dict)):
        if row.get("remainder_classification") not in CANONICAL_STATUSES | {"not_established"}:
            problems.append(f"row {row_id}: remainder_classification {row.get('remainder_classification')!r} outside the closed vocabulary")
        classified.add(row_id)
    bucketed: set[str] = set()
    for ids in (remainder.get("by_classification") or {}).values():
        bucketed.update(ids)
    if bucketed != classified:
        problems.append("remainder by_classification does not partition the row set exactly — hidden or duplicated rows fail closed")

    # exact agreement with a fresh rebuild — the artifact must describe the
    # lane as it is now, byte for byte in content terms
    fresh = build(lane)
    if fresh.get("status") != "established":
        problems.append("fresh rebuild fails closed — current lane sources are contradictory; artifact validity undecidable")
        return problems
    if fresh.get("rows") != rows:
        problems.append("rows diverge from a fresh rebuild of current lane bytes — stale or hand-edited artifact, fail closed")
    if fresh.get("unformalized_remainder", {}).get("by_classification") != remainder.get("by_classification"):
        problems.append("remainder classification diverges from fresh rebuild — fail closed")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--output", type=Path, help="output path — must be outside the lane directory")
    parser.add_argument("--validate", type=Path, help="validate an existing artifact against the lane instead of building")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.validate:
        try:
            artifact = json.loads(args.validate.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(json.dumps({"status": "invalid", "problems": [f"artifact unreadable: {exc}"]}))
            return 1
        problems = validate_artifact(artifact, args.lane)
        print(json.dumps({"status": "valid" if not problems else "invalid", "problems": problems}, indent=2))
        return 0 if not problems else 1
    artifact = build(args.lane)
    text = json.dumps(artifact, indent=2) + "\n"
    if args.output:
        lane_dir = (ROOT / "scenarios" / args.lane).resolve()
        try:
            args.output.resolve().relative_to(lane_dir)
            print(json.dumps({"status": "refused", "problems": ["output path inside the lane — generated artifacts never write into real-lane bytes"]}))
            return 1
        except ValueError:
            pass
        args.output.write_text(text, encoding="utf-8")
    else:
        print(text, end="")
    return 0 if artifact.get("status") == "established" else 1


if __name__ == "__main__":
    sys.exit(main())
