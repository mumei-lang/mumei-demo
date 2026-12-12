"""Deterministic human decision packet generation for open real-migration rows.

Prepares review; never manufactures approval. See
docs/analysis/2026-12-04-human-decision-packets.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import tempfile
from pathlib import Path

import evidence_containment as ec

REPO_ROOT = Path(__file__).resolve().parent.parent

SCHEMA = "mumei-demo.human-decision-packet/v0"

OPEN_STATUSES = {"needs_review", "unformalized"}

LANES = [
    "real_migration_easter3",
    "real_migration_ymd2ord",
    "real_migration_payment_ledger",
]

CANONICAL_ALTERNATIVES = [
    {
        "alternative": "accept",
        "consequences": (
            "The requirement is adopted as written for the stated scope; the "
            "requirement's evidence edges keep their current validation status "
            "and the contract stands for the stated domain only."
        ),
    },
    {
        "alternative": "reject",
        "consequences": (
            "The requirement is excluded; any clauses or validation evidence "
            "edges that depend on it must be re-scoped or dropped, and prior "
            "finite observations for it no longer constrain the contract."
        ),
    },
    {
        "alternative": "narrow_domain",
        "consequences": (
            "The requirement is adopted only for a narrowed input domain; "
            "clauses and validation evidence must be re-derived for the "
            "narrowed domain, and out-of-domain behavior becomes explicitly "
            "out of scope rather than covered."
        ),
    },
    {
        "alternative": "defer",
        "consequences": (
            "The row stays open; no adoption, adequacy, or coverage claim may "
            "be made for this requirement, and dependent evidence edges remain "
            "in their current pending state."
        ),
    },
    {
        "alternative": "reformulate",
        "consequences": (
            "The requirement text is rewritten; existing clauses and evidence "
            "edges must be re-bound to the reformulated text, and prior "
            "validation evidence does not carry over without re-validation."
        ),
    },
]

EVIDENCE_NEEDED = [
    "an externally inspectable human decision artifact recording accept/reject/narrow-domain/defer/reformulate for this row",
    "for unformalized rows: a formalization or an explicit human decision not to formalize",
    "for needs_review rows: human review of the agent-proposed refinement against intended business policy",
]

# Current validation artifact per lane — explicit, never positional fallback:
# each lane names exactly the artifact that is its current validation evidence.
# ymd2ord's current evidence is the post-epoch-refinement reqlinked artifact;
# preferring the stale pre-refinement artifact would drop the live reference.
LANE_VALIDATION_ARTIFACTS = {
    "real_migration_easter3": "spec_validation_current_reqlinked.json",
    "real_migration_ymd2ord": "spec_validation_after_epoch_refinement_reqlinked.json",
    "real_migration_payment_ledger": "spec_validation_current_reqlinked.json",
}

# Reference candidates: (label, relative path inside the lane dir, required)
REFERENCE_CANDIDATES = [
    ("requirement_artifact", "requirements.json", True),
    ("traceability_artifact", "agent_traceability.json", True),
    # evidence/pack.json is deliberately NOT a reference candidate: the pack
    # manifest enumerates packet edges by digest (mumei-demo#546), so a packet
    # digest-pinning the manifest is a circular digest dependency that can
    # never be simultaneously satisfiable. finite host observations are reached
    # through the pack edges consumer-side; absence here is structural honesty,
    # never lost coverage — see docs/analysis/2026-12-04-decision-packet-pack-integration.md
    ("source_scenario_documentation", "README.md", True),
    ("scenario_definition", "scenario.json", False),
]

PROHIBITED_STATUS_VOCABULARY = [
    "approved",
    "approval",
    "adequate",
    "adequacy",
    "correct",
    "correctness",
    "business_suitable",
    "semantically_equivalent",
    "semantic_equivalence",
    "resolved",
    "accepted",
    "rejected",
    "endorsed",
]

STATUS_FIELDS = {"state", "decision", "outcome", "verdict", "resolution", "status_override"}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical(obj) -> bytes:
    return (json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n").encode()


def open_rows(lane_dir: Path) -> list[dict]:
    data = json.loads((lane_dir / "requirements.json").read_text())
    return [r for r in data["requirements"] if r.get("status") in OPEN_STATUSES]


def build_references(lane: str, lane_dir: Path) -> list[dict]:
    refs = []
    validation_rel = LANE_VALIDATION_ARTIFACTS[lane]
    # validation evidence is a required reference per the issue's mandatory
    # digest-bound reference enumeration — missing means fail-closed, never absent-ok
    candidates = [("validation_evidence", validation_rel, True)] + list(REFERENCE_CANDIDATES)
    for label, rel, required in candidates:
        path = lane_dir / rel
        if path.exists():
            refs.append({
                "label": label,
                "path": str(path.relative_to(REPO_ROOT)),
                "present": True,
                "sha256": _sha256(path),
            })
        elif required:
            refs.append({
                "label": label,
                "path": str((lane_dir / rel).relative_to(REPO_ROOT)),
                "present": False,
                "absence_reason": "required reference artifact missing — packet validation must fail closed",
            })
        else:
            refs.append({
                "label": label,
                "path": str((lane_dir / rel).relative_to(REPO_ROOT)),
                "present": False,
                "absence_reason": "reference artifact absent in this lane — absence is not zero evidence and not an adequacy signal",
            })
    return refs


def build_packet(lane: str, row: dict, lane_dir: Path) -> dict:
    requirement = row["requirement"]
    if row["status"] == "unformalized":
        formalization = {
            "state": "absent",
            "note": "no formalization exists for this requirement; absence of formalization is not evidence of vacuity or of adequacy",
        }
    else:
        formalization = {
            "state": "agent_proposed_unendorsed",
            "note": "an agent-proposed refinement exists but carries no human endorsement; see rationale and validation references",
        }
    packet = {
        "schema": SCHEMA,
        "lane": lane,
        "requirement_id": row["id"],
        "decision_question": (
            f"Should the requirement '{requirement}' ({lane} row {row['id']}) be accepted, rejected, "
            "narrowed in domain, deferred, or reformulated?"
        ),
        "current_status": row["status"],
        "rationale": row.get("rationale", ""),
        "formalization": formalization,
        "digest_bound_references": build_references(lane, lane_dir),
        "alternatives": [dict(a) for a in CANONICAL_ALTERNATIVES],
        "evidence_needed_before_adequacy": list(EVIDENCE_NEEDED),
        "state": "pending_human_decision",
        "boundary": (
            "This packet prepares human review only. It does not record or imply approval, rejection, "
            "adequacy, correctness, business suitability, semantic equivalence, or resolution. "
            "Validation status of any evidence edge is unchanged by the existence of this packet."
        ),
    }
    return packet


def markdown_packet(packet: dict) -> str:
    lines = [
        f"# Decision packet: {packet['lane']} {packet['requirement_id']}",
        "",
        f"**State:** `{packet['state']}` — this packet prepares review; it is not a decision.",
        "",
        "## Decision question",
        "",
        packet["decision_question"],
        "",
        "## Current status and rationale",
        "",
        f"- status: `{packet['current_status']}`",
        f"- rationale: {packet['rationale']}",
        "",
        "## Formalization",
        "",
        f"- {packet['formalization']['state']}: {packet['formalization']['note']}",
        "",
        "## Digest-bound references",
        "",
    ]
    for ref in packet["digest_bound_references"]:
        if ref["present"]:
            lines.append(f"- `{ref['label']}`: `{ref['path']}` sha256 `{ref['sha256'][:16]}…`")
        else:
            lines.append(f"- `{ref['label']}`: ABSENT — {ref['absence_reason']}")
    lines += ["", "## Alternatives", ""]
    for alt in packet["alternatives"]:
        lines.append(f"- **{alt['alternative']}** — {alt['consequences']}")
    lines += ["", "## Evidence needed before adequacy could be claimed", ""]
    for item in packet["evidence_needed_before_adequacy"]:
        lines.append(f"- {item}")
    lines += ["", "## Boundary", "", packet["boundary"], ""]
    return "\n".join(lines)


def generate(repo_root: Path, out_root: Path | None = None) -> dict[str, dict[str, bytes]]:
    """Generate all packets. Returns {lane: {relpath: bytes}}."""
    out: dict[str, dict[str, bytes]] = {}
    for lane in LANES:
        lane_dir = repo_root / "scenarios" / lane
        files: dict[str, bytes] = {}
        for row in open_rows(lane_dir):
            packet = build_packet(lane, row, lane_dir)
            base = out_root or lane_dir / "decision_packets"
            rel_json = (base / f"{row['id']}.json").relative_to(repo_root) if (out_root or lane_dir).is_relative_to(repo_root) or out_root is None else None
            key_json = f"{row['id']}.json"
            files[key_json] = _canonical(packet)
            files[f"{row['id']}.md"] = markdown_packet(packet).encode()
        out[lane] = files
    return out


def write_all(repo_root: Path) -> list[Path]:
    written = []
    for lane in LANES:
        lane_dir = repo_root / "scenarios" / lane
        packet_dir = lane_dir / "decision_packets"
        packet_dir.mkdir(exist_ok=True)
        files = generate(repo_root)[lane]
        for name, content in sorted(files.items()):
            path = packet_dir / name
            # Intentional regenerable output: deterministic generated packets
            # are allowed to replace their committed predecessors byte-for-byte,
            # but never through a symlink or over a non-regular file, and never
            # leaving a partial target behind.
            ec.atomic_replace_bytes(path, content)
            written.append(path)
    return written


def check_all(repo_root: Path) -> list[str]:
    """Return list of stale/missing/extra files (empty means clean)."""
    problems = []
    for lane in LANES:
        lane_dir = repo_root / "scenarios" / lane
        packet_dir = lane_dir / "decision_packets"
        expected = generate(repo_root)[lane]
        for name, content in sorted(expected.items()):
            path = packet_dir / name
            if not path.exists():
                problems.append(f"{lane}/decision_packets/{name}: missing (stale — regenerate)")
            elif path.read_bytes() != content:
                problems.append(f"{lane}/decision_packets/{name}: content drift (stale — regenerate)")
        if packet_dir.exists():
            for path in sorted(packet_dir.iterdir()):
                if path.name not in expected:
                    problems.append(f"{lane}/decision_packets/{path.name}: unexpected extra artifact (not generated from open rows)")
    return problems


# ---------------- fail-closed validation ----------------

def validate_packet(packet: dict, repo_root: Path) -> list[str]:
    problems = []
    if packet.get("schema") != SCHEMA:
        problems.append(f"schema must be {SCHEMA}")
    if packet.get("state") != "pending_human_decision":
        problems.append("state must be exactly 'pending_human_decision' — packets never record decisions")
    for key in STATUS_FIELDS:
        value = packet.get(key)
        if isinstance(value, str) and key != "state":
            problems.append(f"fabricated decision surface: key '{key}' must not be present in a review packet")
    blob = json.dumps({k: v for k, v in packet.items() if k in STATUS_FIELDS or k in ("state",)}, sort_keys=True)
    for word in PROHIBITED_STATUS_VOCABULARY:
        if word in blob.lower():
            problems.append(f"prohibited decision/approval vocabulary '{word}' in packet status surface")
    for key in ("decision_record", "approval", "human_decision", "signoff", "sign_off"):
        if key in packet:
            problems.append(f"fabricated human decision artifact key '{key}' — no externally inspectable decision exists")
    alts = packet.get("alternatives")
    canonical_names = [a["alternative"] for a in CANONICAL_ALTERNATIVES]
    if not isinstance(alts, list) or [a.get("alternative") for a in alts] != canonical_names:
        problems.append(f"alternatives must be exactly the canonical set {canonical_names} in order")
    else:
        for a in alts:
            if not a.get("consequences"):
                problems.append(f"alternative {a.get('alternative')} missing consequences")
    refs = packet.get("digest_bound_references")
    if not isinstance(refs, list) or not refs:
        problems.append("digest_bound_references missing or empty")
    else:
        labels = set()
        validation_entries = [r for r in refs if r.get("label") == "validation_evidence"]
        if len(validation_entries) > 1:
            problems.append("at most one validation_evidence reference per packet — duplicate labels are ambiguous")
        for ref in refs:
            labels.add(ref.get("label"))
            if ref.get("present"):
                path = repo_root / ref.get("path", "")
                if not path.exists():
                    problems.append(f"referenced artifact missing: {ref.get('path')}")
                elif ref.get("sha256") != _sha256(path):
                    problems.append(f"digest mismatch for {ref.get('path')} — stale or tampered reference")
            elif not ref.get("absence_reason"):
                problems.append(f"absent reference {ref.get('label')} lacks explicit absence_reason — evidence absence must never read as zero/adequacy")
        validation_refs = [r for r in refs if r.get("label") == "validation_evidence"]
        if validation_refs and not validation_refs[0].get("present"):
            problems.append("validation_evidence reference absent — current validation evidence is a mandatory digest-bound reference, never optional")
        required_labels = {"requirement_artifact", "traceability_artifact", "source_scenario_documentation", "validation_evidence"}
        missing = required_labels - labels
        if missing:
            problems.append(f"missing required reference labels: {sorted(missing)}")
    for key in ("decision_question", "current_status", "rationale", "formalization", "evidence_needed_before_adequacy", "boundary"):
        if key not in packet:
            problems.append(f"missing required packet key '{key}'")
    if packet.get("current_status") not in OPEN_STATUSES:
        problems.append("packet current_status must be an open status — closed or approved rows must never get packets")
    return problems


def validate_coverage(repo_root: Path) -> list[str]:
    """Every open row has exactly one packet; no packet exists for non-open rows."""
    problems = []
    for lane in LANES:
        lane_dir = repo_root / "scenarios" / lane
        packet_dir = lane_dir / "decision_packets"
        expected_ids = sorted(r["id"] for r in open_rows(lane_dir))
        actual_ids = sorted(p.stem for p in packet_dir.glob("*.json")) if packet_dir.exists() else []
        for rid in expected_ids:
            if rid not in actual_ids:
                problems.append(f"{lane}: open row {rid} has no packet — omitted open row")
        for pid in actual_ids:
            if pid not in expected_ids:
                problems.append(f"{lane}: packet {pid} exists but the row is not open — fabricated or stale packet")
            elif actual_ids.count(pid) != 1:
                problems.append(f"{lane}: packet {pid} duplicated")
    return problems


def validate_all(repo_root: Path) -> list[str]:
    problems = validate_coverage(repo_root)
    for lane in LANES:
        packet_dir = repo_root / "scenarios" / lane / "decision_packets"
        if not packet_dir.exists():
            continue
        for path in sorted(packet_dir.glob("*.json")):
            try:
                packet = json.loads(path.read_text())
            except json.JSONDecodeError as exc:
                problems.append(f"{path}: malformed JSON: {exc}")
                continue
            for problem in validate_packet(packet, repo_root):
                problems.append(f"{path.relative_to(repo_root)}: {problem}")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed packets are stale")
    parser.add_argument("--validate", action="store_true", help="fail-closed validation of committed packets")
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.check:
        problems = check_all(REPO_ROOT)
        if problems:
            for p in problems:
                print(f"STALE: {p}", file=sys.stderr)
            return 1
        print("decision packets are up to date")
        return 0
    if args.validate:
        problems = validate_all(REPO_ROOT)
        if problems:
            for p in problems:
                print(f"INVALID: {p}", file=sys.stderr)
            return 1
        print("decision packets validate clean")
        return 0
    written = write_all(REPO_ROOT)
    print(f"wrote {len(written)} packet files")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
