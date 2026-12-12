#!/usr/bin/env python3
"""Integrate human decision packets into real-migration evidence packs (mumei-demo#546).

Additive evidence-chain integration only. For each real-migration lane this
enumerates every open-row decision packet exactly once in the lane's
``evidence/pack.json`` as a digest-pinned artifact edge, so a consumer
inspecting the pack can discover that review preparation exists and packet
drift is visible in the pack digest graph.

Load-bearing boundaries, enforced fail-closed:

- packets are classified ``evidence_role: review_preparation`` — never
  approval, adequacy, correctness, resolution, or requirement-status evidence;
  any approval-shaped classification vocabulary in the packet edges fails
  validation;
- the edge_class remains ``content_identity`` — the edge pins bytes, nothing
  more (consumer-pilot re-checkers require this class per artifact);
- requirement rows are never touched: integration never modifies
  ``requirements.json``, open rows stay ``needs_review``/``unformalized``, and
  business approval stays ``not_established`` — the validation re-reads the
  requirements artifact afterwards and fails if integration laundered status;
- Markdown copies are documentation, not separate evidence edges (no clear
  consumer need — the machine-readable packet is the evidence);
- exact coverage: one edge per open-row packet, no edges for closed rows,
  no stale edges for rows no longer open, digest pinned to the committed
  packet bytes.

``--check`` fails when committed packs are stale relative to the packets on
disk; otherwise the packs are regenerated deterministically in place.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import evidence_containment as ec

ROOT = Path(__file__).resolve().parents[1]

OPEN_STATUSES = {"needs_review", "unformalized"}

LANES = {
    "easter3": ROOT / "scenarios" / "real_migration_easter3",
    "ymd2ord": ROOT / "scenarios" / "real_migration_ymd2ord",
    "payment_ledger": ROOT / "scenarios" / "real_migration_payment_ledger",
}

PACKET_EDGE_ID_PREFIX = "decision_packet_"
REVIEW_PREPARATION_ROLE = "review_preparation"
NOT_EVIDENCE_FOR = ["approval", "adequacy", "correctness", "resolution", "requirement_status"]

# approval-shaped vocabulary that must never classify a packet edge — presence
# in the role/negation surface is a laundering attempt, failing closed
APPROVAL_SHAPED_VOCABULARY = {
    "approved", "approval", "adequate", "adequacy", "correct", "correctness",
    "resolved", "resolution", "accepted", "rejected", "endorsed", "requirement_status_evidence",
}


PACKET_SCHEMA = "mumei-demo.human-decision-packet/v0"
PACKET_REQUIRED_STATE = "pending_human_decision"
# decision-surface keys that must never exist in a review-preparation packet —
# presence means the packet claims a decision that never happened
# decision-shaped key tokens, scanned recursively across the whole packet
# object tree: keys are normalized (camelCase → snake, lowercase, separator
# split) and any segment matching a token fails closed — approved_by,
# approvalStatus, meta.decision all launder through an exact-key list but never
# through this scan. *values* are never scanned: alternatives legitimately
# carry accept/reject strings as values, and scanning values would false-positive.
DECISION_SHAPED_KEY_TOKENS = {
    "approval", "approved", "accepted", "rejected", "decided", "adopted",
    "decision", "outcome", "verdict", "resolution", "signoff", "endorsement",
    "endorsed",
}
# canonical allowlist: exactly one key at exactly one position — top-level,
# case-sensitive `decision_question`. it asks the question, never answers it.
# a nested or case-variant lookalike is laundering, never schema.
def is_canonical_decision_question(key: object, path: str) -> bool:
    return key == "decision_question" and path == ""


def key_segments(key: object) -> set[str]:
    if not isinstance(key, str):
        return set()
    split = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", key).lower()
    return {s for s in re.split(r"[^a-z0-9]+", split) if s}


def segment_matches_decision_token(segment: str) -> bool:
    # substring, never exact: unapproved/finaldecision launder through exact
    # matching but contain the decision-shaped token
    return any(token in segment for token in DECISION_SHAPED_KEY_TOKENS)


def scan_decision_shaped_keys(node: object, path: str, prefix: str, problems: list[str]) -> None:
    if isinstance(node, dict):
        for key, value in node.items():
            if not is_canonical_decision_question(key, path) and any(segment_matches_decision_token(s) for s in key_segments(key)):
                problems.append(f"{prefix}: decision-shaped key {key!r} at {path or '<root>'} — a packet carrying decision content is fabricated approval, not review preparation")
            scan_decision_shaped_keys(value, f"{path}.{key}" if path else key, prefix, problems)
    elif isinstance(node, list):
        for index, item in enumerate(node):
            scan_decision_shaped_keys(item, f"{path}[{index}]", prefix, problems)



def lane_dir_name_for(lane: str) -> str:
    return LANES[lane].name if lane in LANES else f"real_migration_{lane}"


def validate_packet_bytes(packet: object, lane: str, row_id: str, owning_lane: str | None = None) -> list[str]:
    """Independent fail-closed validation that the pinned packet bytes genuinely
    are review preparation — never re-using the generator's validator, so a
    defect shared by generator and integration cannot align. An approval-shaped
    packet must never be pinnable as review_preparation evidence, even with a
    mechanically consistent digest."""
    problems = []
    prefix = f"{lane}/decision_packets/{row_id}.json"
    if not isinstance(packet, dict):
        return [f"{prefix}: packet is not an object — unverifiable content must never pin as review preparation"]
    if packet.get("schema") != PACKET_SCHEMA:
        problems.append(f"{prefix}: schema must be exactly {PACKET_SCHEMA} — stale or migrated schema is not verifiable review preparation")
    # identity binding: digest pinning establishes the bytes, but only this
    # comparison establishes which row/lane those bytes concern — a packet
    # copied from another row or lane never counts as coverage for this edge,
    # even with a mechanically consistent digest
    if not isinstance(packet.get("requirement_id"), str) or packet.get("requirement_id") != row_id:
        problems.append(f"{prefix}: requirement_id must be exactly {row_id!r} — a packet copied from another row never counts as coverage for this edge")
    expected_lane = owning_lane if owning_lane is not None else lane_dir_name_for(lane)
    if not isinstance(packet.get("lane"), str) or packet.get("lane") != expected_lane:
        problems.append(f"{prefix}: lane must be exactly {expected_lane!r} — a cross-lane packet copy never counts as coverage")
    if packet.get("state") != PACKET_REQUIRED_STATE:
        problems.append(f"{prefix}: state must be exactly pending_human_decision — anything else is a fabricated decision, never review preparation")
    scan_decision_shaped_keys(packet, "", prefix, problems)
    state_value = packet.get("state")
    surface = json.dumps({"state": state_value}).lower()
    for word in APPROVAL_SHAPED_VOCABULARY:
        if word in surface:
            problems.append(f"{prefix}: approval-shaped vocabulary {word!r} in packet status surface — content contradicts the review_preparation role it would be pinned under")
    return problems


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def open_row_ids(lane_dir: Path) -> list[str]:
    data = load_json(lane_dir / "requirements.json")
    return sorted(r["id"] for r in data["requirements"] if r.get("status") in OPEN_STATUSES)


def expected_packet_entries(lane: str, lane_dir: Path) -> tuple[list[dict], list[str]]:
    """Mechanically derive the exact packet edge set from open rows and the
    committed packet bytes. Returns (entries, problems) — a missing packet file
    for an open row is a coverage problem, never silently absent evidence."""
    problems = []
    entries = []
    for row_id in open_row_ids(lane_dir):
        packet_path = lane_dir / "decision_packets" / f"{row_id}.json"
        rel = f"scenarios/{lane_dir.name}/decision_packets/{row_id}.json"
        if not packet_path.exists():
            problems.append(f"{lane}: open row {row_id} has no committed packet — coverage incomplete, evidence absence is never zero")
            continue
        entries.append({
            "id": f"{PACKET_EDGE_ID_PREFIX}{row_id}",
            "path": rel,
            "sha256": sha256_bytes(packet_path.read_bytes()),
            "edge_class": "content_identity",
            "producer_classification": "content_identity",
            "evidence_role": REVIEW_PREPARATION_ROLE,
            "not_evidence_for": list(NOT_EVIDENCE_FOR),
        })
    return entries, problems


def validate_edge_surfaces(entries: list[dict], lane: str) -> list[str]:
    """Fail-closed validation of the classification surface itself: no
    approval-shaped vocabulary may classify a packet edge, the role must be
    exactly review_preparation, and the negation list must be intact."""
    problems = []
    for entry in entries:
        eid = entry.get("id", "<unknown>")
        if entry.get("evidence_role") != REVIEW_PREPARATION_ROLE:
            problems.append(f"{lane}/{eid}: evidence_role must be exactly 'review_preparation' — anything stronger is status laundering")
        if entry.get("not_evidence_for") != NOT_EVIDENCE_FOR:
            problems.append(f"{lane}/{eid}: not_evidence_for negation list must be exactly the pinned boundary — a weakened negation is structural failure")
        surface = json.dumps({k: v for k, v in entry.items() if k in ("evidence_role", "edge_class", "producer_classification")}).lower()
        for word in APPROVAL_SHAPED_VOCABULARY:
            if word in surface:
                problems.append(f"{lane}/{eid}: approval-shaped vocabulary '{word}' in packet edge classification surface")
    return problems


def merge_entries(pack: dict, entries: list[dict]) -> dict:
    """Replace the packet-edge slice of the pack deterministically: non-packet
    artifacts keep their order and content; packet edges follow, sorted by id.
    Stale packet edges (rows no longer open) are dropped."""
    kept = [a for a in pack.get("artifacts", []) if not str(a.get("id", "")).startswith(PACKET_EDGE_ID_PREFIX)]
    merged = dict(pack)
    merged["artifacts"] = kept + sorted(entries, key=lambda a: a["id"])
    return merged


def validate_merged_pack(lane: str, lane_dir: Path, pack: dict, entries: list[dict]) -> list[str]:
    problems = []
    artifacts = pack.get("artifacts", [])
    packet_edges = [a for a in artifacts if str(a.get("id", "")).startswith(PACKET_EDGE_ID_PREFIX)]

    open_ids = set(open_row_ids(lane_dir))
    edged_rows = {a["id"][len(PACKET_EDGE_ID_PREFIX):] for a in packet_edges}

    for row_id in sorted(open_ids - edged_rows):
        problems.append(f"{lane}: open row {row_id} packet omitted from pack — omitted packet edge")
    for row_id in sorted(edged_rows - open_ids):
        problems.append(f"{lane}: packet edge {row_id} covers a closed or absent row — closed-row packet inclusion is a fabricated approval surface")

    expected = {e["id"]: e for e in entries}
    for edge in packet_edges:
        want = expected.get(edge["id"])
        if want is None:
            problems.append(f"{lane}/{edge['id']}: extra/stale packet edge not derivable from open rows")
            continue
        if edge.get("sha256") != want["sha256"]:
            problems.append(f"{lane}/{edge['id']}: digest mismatch — edge does not pin the committed packet bytes")
        for key in ("path", "edge_class", "producer_classification", "evidence_role", "not_evidence_for"):
            if edge.get(key) != want[key]:
                problems.append(f"{lane}/{edge['id']}: field {key} drifted from mechanical expectation")

    problems.extend(validate_edge_surfaces(packet_edges, lane))

    # requirement-status laundering protection: rewriting requirement statuses
    # means editing requirements.json, which must break the pack's own digest
    # pin for the requirements artifact. verify the pin binds the committed
    # bytes — a drifted pin means either stale pack or laundered statuses,
    # and either way the evidence chain is broken fail-closed.
    requirements_rel = f"scenarios/{lane_dir.name}/requirements.json"
    for artifact in pack.get("artifacts", []):
        if artifact.get("path") == requirements_rel or artifact.get("id") == "requirements_artifact":
            actual = sha256_bytes((lane_dir / "requirements.json").read_bytes())
            if artifact.get("sha256") != actual:
                problems.append(
                    f"{lane}: requirements artifact digest pin does not match committed bytes — "
                    "requirement statuses may have been rewritten after pinning; status laundering fails closed"
                )
            break
    else:
        problems.append(f"{lane}: no requirements artifact edge in pack — requirement-status pinning absent, coverage of open rows is unverifiable")

    # content validation: a consistent digest is never enough — the pinned
    # packet bytes must genuinely be review preparation, or the edge's
    # evidence_role claim contradicts the content it pins
    for edge in packet_edges:
        row_id = edge["id"][len(PACKET_EDGE_ID_PREFIX):]
        packet_file = lane_dir / "decision_packets" / f"{row_id}.json"
        if packet_file.exists():
            try:
                packet = json.loads(packet_file.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                problems.append(f"{lane}/decision_packets/{row_id}.json: malformed JSON — unverifiable content must never pin as review preparation: {exc}")
                continue
            problems.extend(validate_packet_bytes(packet, lane, row_id, owning_lane=lane_dir.name))

    # duplicate edge id detection — exactly once means exactly once
    ids = [a.get("id") for a in artifacts]
    for eid in ids:
        if ids.count(eid) != 1:
            problems.append(f"{lane}: duplicate artifact edge id {eid!r}")
    return problems


def render(pack: dict) -> str:
    return json.dumps(pack, indent=2, ensure_ascii=True) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if committed packs are stale — never regenerate")
    return parser


def pack_target_closure_problems(pack_path: Path) -> tuple[list[str], bool]:
    """Fail-closed write/read closure for pack.json, evaluated BEFORE any
    read or byte comparison: a symlinked pack (even one whose victim bytes
    are identical to the regenerated ideal) or a symlinked parent component
    is contamination surface, never a pass. Reading or comparing through
    the symlink first would let a byte-identical outside victim bypass the
    closure entirely.

    Returns (problems, remediable): remediable is True only for a symlinked
    target with otherwise clean parents. Remediation is never performed
    automatically (see main): the flag only classifies the anomaly shape."""
    problems: list[str] = []
    remediable = False
    target_symlink = pack_path.is_symlink()
    if target_symlink:
        problems.append("pack.json target is a symlink — never read, compared, or written through")
    elif pack_path.exists() and not pack_path.is_file():
        problems.append("pack.json target exists but is not a regular file")
    parent_symlink = False
    for parent in (pack_path.parent, *pack_path.parent.parents):
        if parent.is_symlink():
            problems.append(f"pack.json parent component is a symlink: {parent}")
            parent_symlink = True
            break
    if target_symlink and not parent_symlink:
        remediable = True
    return problems, remediable


def main() -> int:
    args = build_parser().parse_args()

    problems: list[str] = []
    for lane, lane_dir in sorted(LANES.items()):
        pack_path = lane_dir / "evidence" / "pack.json"
        closure, _remediable = pack_target_closure_problems(pack_path)
        if closure:
            # Refusal, never silent remediation: regenerating without the
            # original pack bytes would fabricate a degraded pack missing
            # every non-packet artifact, so the only safe response is a loud
            # fail-closed problem. The operator remedy is restoring the
            # committed pack (e.g. git checkout) and re-running — and no
            # passing state can ever contain a symlink, because this closure
            # runs before any read, comparison, or write.
            problems.extend(f"{lane}: {problem}" for problem in closure)
            continue
        pack = load_json(pack_path)
        entries, coverage_problems = expected_packet_entries(lane, lane_dir)
        problems.extend(coverage_problems)
        merged = merge_entries(pack, entries)
        if args.check:
            # semantic validation of the committed pack — coverage, digests and
            # classification surfaces are checked as they exist on disk, never
            # against the regenerated ideal (that would be vacuous)
            problems.extend(validate_merged_pack(lane, lane_dir, pack, entries))
            if render(merged) != pack_path.read_text(encoding="utf-8"):
                problems.append(f"{lane}: pack.json stale — regenerate with scripts/integrate_decision_packet_edges.py")
        else:
            problems.extend(validate_merged_pack(lane, lane_dir, merged, entries))
            text = render(merged)
            # Clean regular byte-identical file: intentional no-op (nothing
            # to regenerate). The comparison only ever runs after the closure
            # above, so it can never silently tolerate a symlink.
            if text != pack_path.read_text(encoding="utf-8"):
                # Intentional regenerable output: the pack is deterministically
                # regenerated in place when stale — atomically, never through a
                # symlink, never partially.
                ec.atomic_replace_bytes(pack_path, text.encode("utf-8"))

    result = {
        "schema": "mumei-demo.decision-packet-pack-integration/v0",
        "status": "pass" if not problems else "fail",
        "problems": problems,
        "boundary": (
            "decision packet edges are review-preparation evidence only — never approval, adequacy, "
            "correctness, resolution, or requirement-status evidence; requirement rows and business "
            "approval not_established are unchanged; no human decision is fabricated or implied"
        ),
    }
    print(json.dumps(result, indent=2) + "", end="")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
