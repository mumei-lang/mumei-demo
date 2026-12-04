"""Validate migration decision-record artifacts (mumei-demo#556).

A decision record is the machine-readable artifact that *would* consume a
real externally inspectable decision into the refinement loop. It is separate
from the review-preparation packet and digest-bound to the exact packet bytes
it answers.

Authority discipline — the boundary this validator exists to enforce:
- `agent-authored-rehearsal`: valid ONLY as rehearsal input. Never
  authoritative for a real migration lane, never human approval evidence.
  Commit authorship is not human review in this repository's agent-driven
  workflow;
- `human-external`: must carry concrete externally inspectable provenance —
  a kind (github_issue_comment / github_pr_review / github_pr_approval), a
  URL on github.com referencing a specific issue/PR comment or review, the
  actor login, and exact content binding (the decision text plus its sha256).
  The validator checks concreteness of shape only; verifying the external
  event itself is an external act. Actorless, self-referential, malformed,
  or shape-incomplete claims fail closed — absence of proof is never proof;
- any other authority class fails closed as unknown vocabulary.

Fail-closed conditions: missing packet digest binding, unknown decision
vocabulary, closed or nonexistent target row, hidden cross-row effects,
approval-shaped laundering anywhere in the record, malformed valid-JSON
shapes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import narrow_domain as nd
import reformulate as rf

SCHEMA = "mumei-demo.migration-decision-record/v0"
DECISION_VOCABULARY = {"accept", "reject", "narrow_domain", "defer", "reformulate"}
AUTHORITY_CLASSES = {"agent-authored-rehearsal", "human-external"}
HUMAN_PROVENANCE_KINDS = {"github_issue_comment", "github_pr_review", "github_pr_approval"}
APPROVAL_LAUNDERING = re.compile(r"\b(approved|accepted as correct|production.?ready|sign.?off|lgtm|correctness verified)\b", re.I)
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _valid_provenance_url(url: str, kind: object) -> bool:
    """Strict concrete-shape check: host exactly github.com, no query, path
    /owner/repo/issues/<digits> or /owner/repo/pull/<digits>, fragment exactly
    issuecomment-<digits> / pullrequestreview-<digits> / discussion_r<digits>
    — the fragment is mandatory because a floating issue/PR url is not a
    concrete externally inspectable event. Kind must match the surface."""
    try:
        parts = urlparse(url)
    except ValueError:
        return False
    if parts.scheme != "https" or parts.netloc != "github.com" or parts.query or parts.params:
        return False
    path = parts.path
    frag = parts.fragment
    issue = re.fullmatch(r"/[^/]+/[^/]+/issues/[0-9]+", path)
    pull = re.fullmatch(r"/[^/]+/[^/]+/pull/[0-9]+", path)
    if issue:
        if kind != "github_issue_comment":
            return False
        # a floating issue url is not concrete externally inspectable provenance —
        # the exact comment is mandatory
        return re.fullmatch(r"issuecomment-[0-9]+", frag) is not None
    if pull:
        if kind not in {"github_pr_review", "github_pr_approval"}:
            return False
        return re.fullmatch(r"pullrequestreview-[0-9]+", frag) is not None or re.fullmatch(r"discussion_r[0-9]+", frag) is not None
    return False


def validate_record(record: object, *, packet_bytes: bytes | None, open_rows: set[str], lane: str) -> list[str]:
    """Validate one decision record. Returns problems — empty means valid
    for its declared authority class (which itself bounds usability)."""
    problems: list[str] = []
    if not isinstance(record, dict):
        return ["decision record top level is not an object — malformed shapes fail closed"]
    if record.get("schema") != SCHEMA:
        problems.append(f"schema {record.get('schema')!r} — must be exactly {SCHEMA!r}")

    # --- identity and targeting
    if record.get("lane") != lane:
        problems.append(f"lane {record.get('lane')!r} — must be exactly {lane!r}; wrong-lane records never apply")
    row = record.get("row")
    if not isinstance(row, str) or not row:
        problems.append("row missing or not a string — untargeted records never apply")
    elif row not in open_rows:
        problems.append(f"row {row!r} is not an open row in the lane — decisions targeting closed or nonexistent rows fail closed")
    decision = record.get("decision")
    if decision not in DECISION_VOCABULARY:
        problems.append(f"decision {decision!r} outside the pinned vocabulary {sorted(DECISION_VOCABULARY)}")

    # --- domain restriction content: exactly narrow_domain may carry it, and
    # only in the validated exact shape — mismatched or malformed content is
    # never consumable
    restriction = record.get("domain_restriction")
    if restriction is not None:
        if decision != "narrow_domain":
            problems.append(
                f"domain_restriction present but decision is {decision!r} — restriction content is exactly "
                "the narrow_domain command shape; schema/decision mismatches fail closed"
            )
        else:
            problems.extend(nd.validate_domain_restriction(restriction))
    revised = record.get("revised_clauses")
    if revised is not None:
        if decision != "reformulate":
            problems.append(
                f"revised_clauses present but decision is {decision!r} — revised clause content is exactly "
                "the reformulate command shape; schema/decision mismatches fail closed"
            )
        else:
            problems.extend(rf.validate_revised_clauses(revised))
    elif decision == "reformulate":
        problems.append(
            "decision is reformulate but revised_clauses absent — reformulation content is exactly the "
            "human-typed clauses, never invented; fail closed"
        )
    rationale = record.get("rationale")
    if not isinstance(rationale, str) or len(rationale.strip()) < 20:
        problems.append("rationale missing or trivially short — a decision without reasoning is never consumable")
    affected = record.get("affected_rows")
    if not isinstance(affected, list) or any(not isinstance(r, str) for r in affected):
        problems.append("affected_rows missing or malformed — cross-row effects must be enumerated, never hidden")
    elif row in affected:
        problems.append("affected_rows contains the decision row itself — self-inclusion hides the enumeration's meaning")

    # --- packet digest binding
    binding = record.get("packet_binding")
    if not isinstance(binding, dict):
        problems.append("packet_binding missing — a decision answers exact packet bytes, never a floating row label")
    else:
        digest = binding.get("packet_sha256")
        if not isinstance(digest, str) or not HEX64.match(digest):
            problems.append("packet_binding.packet_sha256 missing or malformed — digest binding must be explicit")
        elif packet_bytes is None:
            problems.append("packet bytes unavailable — the digest binding is unverifiable and a decision answers exact packet bytes; absence of bytes is never verification, fail closed")
        elif hashlib.sha256(packet_bytes).hexdigest() != digest:
            problems.append("packet digest mismatch — the record answers different bytes than the lane's packet; stale decisions fail closed")

    # --- authority
    authority = record.get("authority")
    if not isinstance(authority, dict):
        problems.append("authority missing or not an object — every decision carries an explicit authority class")
    else:
        cls = authority.get("class")
        if cls not in AUTHORITY_CLASSES:
            problems.append(f"authority class {cls!r} outside the pinned vocabulary — unknown authority never consumes")
        elif cls == "human-external":
            prov = authority.get("provenance")
            if not isinstance(prov, dict):
                problems.append("human-external authority without provenance object — actorless claims fail closed")
            else:
                kind = prov.get("kind")
                if kind not in HUMAN_PROVENANCE_KINDS:
                    problems.append(f"provenance kind {kind!r} outside {sorted(HUMAN_PROVENANCE_KINDS)} — unverifiable authority claims fail closed")
                url = prov.get("url")
                if not isinstance(url, str) or not _valid_provenance_url(url, kind):
                    problems.append("provenance url missing or not a concrete github.com issue/PR reference — self-referential or floating claims fail closed")
                actor = prov.get("actor")
                if not isinstance(actor, str) or not actor.strip():
                    problems.append("provenance actor missing — actorless authority claims fail closed")
                content = prov.get("decision_text")
                csha = prov.get("decision_text_sha256")
                if not isinstance(content, str) or not content.strip():
                    problems.append("provenance decision_text missing — exact content binding is mandatory")
                elif not isinstance(csha, str) or not HEX64.match(csha):
                    problems.append("provenance decision_text_sha256 missing or malformed")
                elif hashlib.sha256(content.encode()).hexdigest() != csha:
                    problems.append("provenance content binding mismatch — decision_text does not match its pinned digest")

    # --- approval-shaped laundering scan over every string value
    def scan(node, path):
        if isinstance(node, str):
            if APPROVAL_LAUNDERING.search(node):
                problems.append(f"approval-shaped laundering at {path} — decision records never carry correctness or approval claims")
        elif isinstance(node, dict):
            for k, v in node.items():
                scan(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                scan(v, f"{path}[{i}]")
    scan(record, "record")
    return problems


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--packet", type=Path, help="packet bytes the record must answer")
    parser.add_argument("--open-rows", default="", help="comma-separated open row ids in the lane")
    parser.add_argument("--lane", required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        record = json.loads(args.record.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "invalid", "problems": [f"record unreadable: {exc}"]}, indent=2))
        return 1
    packet_bytes = None
    if args.packet:
        if args.packet.is_file():
            packet_bytes = args.packet.read_bytes()
        else:
            print(json.dumps({"status": "invalid", "problems": ["--packet path does not exist — packet bytes are mandatory for digest verification, fail closed"]}, indent=2))
            return 1
    open_rows = {r.strip() for r in args.open_rows.split(",") if r.strip()}
    problems = validate_record(record, packet_bytes=packet_bytes, open_rows=open_rows, lane=args.lane)
    print(json.dumps({"status": "invalid" if problems else "valid", "problems": problems}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
