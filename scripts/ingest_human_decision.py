"""Offline ingestion validation of externally inspectable human decision events (mumei-demo#560).

The ingestion path verifies a PINNED external-event record — a fixture-recorded
or retrieval-recorded GitHub issue-comment / PR-review event — against every
check that can be performed offline, and decides whether the event carries a
valid structured migration-row decision.

Hard boundaries, machine-enforced:

- OFFLINE ONLY. This validator never performs network access and never will;
  live retrieval is a separate concern and its output is just another pinned
  record, never independent verification. A copied API response is
  producer-declared evidence about the event, classified honestly — retrieval
  metadata is recorded, not trusted.
- No LLM interpretation, ever. A decision exists only as an exact structured
  command block inside the event body. Unstructured natural language is never
  interpreted as a decision — bodies without exactly one well-formed command
  block carry no decision.
- GitHub comment ability is not decision authority: the actor must be in the
  pinned authorized-actor policy, and bot/agent accounts are rejected even if
  allowlisted by mistake.
- A Devin session message, commit authorship, or PR author identity is never
  decision evidence — only the exact external event pinned in the record.
- Even a fully valid human decision is a business/domain decision record.
  It is never approval, correctness, production or business adequacy, or
  semantic-equivalence evidence.

Structured command format: the comment/review body IS the decision. The
entire body must be exactly one JSON object of schema
``mumei-demo.human-decision-command/v0`` with exactly the keys ``schema``,
``lane``, ``requirement_id``, ``decision``, ``rationale``, ``affected_rows`` — no more, no less.
No natural language around it, no Markdown fences, no line-oriented
extraction: anything that is not exactly one well-formed command object is
not a decision at all. Multiple decisions in one event are impossible by
construction; any deviation fails closed. Because the whole body is the
command, the pinned body digest binds the decision content exactly.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import validate_decision_record as vdr  # noqa: E402

class DuplicateKeyError(ValueError):
    pass


def _no_duplicate_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise DuplicateKeyError(f"duplicate key {k!r}")
        out[k] = v
    return out


def strict_loads(text: str):
    """JSON with duplicate keys rejected — at a trust boundary, parser-dependent
    last-wins ambiguity is never acceptable."""
    return json.loads(text, object_pairs_hook=_no_duplicate_object)


EVENT_SCHEMA = "mumei-demo.external-decision-event/v0"
INGESTION_SCHEMA = "mumei-demo.human-decision-ingestion/v0"
POLICY_SCHEMA = "mumei-demo.decision-actor-policy/v0"
COMMAND_SCHEMA = "mumei-demo.human-decision-command/v0"
COMMAND_SCHEMA_V1 = "mumei-demo.human-decision-command/v1"
COMMAND_SCHEMA_V2 = "mumei-demo.human-decision-command/v2"
COMMAND_KEYS_EXACT = {"schema", "lane", "requirement_id", "decision", "rationale", "affected_rows"}
COMMAND_KEYS_V1_EXACT = COMMAND_KEYS_EXACT | {"domain_restriction"}
COMMAND_KEYS_V2_EXACT = COMMAND_KEYS_EXACT | {"revised_clauses"}
HEX64 = re.compile(r"^[0-9a-f]{64}$")
LAUNDERING = vdr.APPROVAL_LAUNDERING

ROOT = Path(__file__).resolve().parents[1]
POLICY_PATH = ROOT / "policy" / "authorized_decision_actors.json"


def load_policy(path: Path = POLICY_PATH) -> dict:
    doc = strict_loads(path.read_text(encoding="utf-8"))
    if doc.get("schema") != POLICY_SCHEMA or not isinstance(doc.get("authorized_actors"), list):
        raise ValueError("decision actor policy malformed — fail closed")
    return doc


def actor_forbidden(actor: str, policy: dict) -> str | None:
    """Bot/agent accounts are never authorized, even if allowlisted by mistake."""
    low = actor.lower()
    if low.endswith("[bot]") or "[bot]" in low:
        return "bot account — bot/agent actors are never decision authority regardless of the allowlist"
    if low.startswith("devin") or "devin-ai" in low or low.endswith("-agent") or low.endswith("_agent"):
        return "agent-shaped account — agent actors are never decision authority regardless of the allowlist"
    if actor not in policy.get("authorized_actors", []):
        return "actor not in the authorized-decision-actor policy — GitHub comment ability is not decision authority"
    return None


def extract_command(body: str) -> tuple[dict | None, str | None]:
    """Parse the whole body as exactly one human-decision-command object.
    Returns (command, None) or (None, problem). No natural language, no
    Markdown fences, no extra keys, no partial interpretation — anything
    else is not a decision."""
    try:
        doc = strict_loads(body)
    except DuplicateKeyError as exc:
        return None, f"command body contains a duplicate key ({exc}) — parser-dependent ambiguity is never a decision, fail closed"
    except json.JSONDecodeError:
        return None, "body is not a single JSON object — the whole body must be the structured command; natural language is never interpreted"
    if not isinstance(doc, dict):
        return None, "body JSON is not an object — malformed shapes fail closed"
    schema = doc.get("schema")
    if schema == COMMAND_SCHEMA:
        expected_keys = COMMAND_KEYS_EXACT
    elif schema == COMMAND_SCHEMA_V1:
        expected_keys = COMMAND_KEYS_V1_EXACT
    elif schema == COMMAND_SCHEMA_V2:
        expected_keys = COMMAND_KEYS_V2_EXACT
    else:
        return None, f"command schema {schema!r} — must be exactly {COMMAND_SCHEMA!r}, {COMMAND_SCHEMA_V1!r} or {COMMAND_SCHEMA_V2!r}"
    keys = set(doc)
    if keys != expected_keys:
        extra = sorted(keys - expected_keys)
        missing = sorted(expected_keys - keys)
        return None, f"command keys must be exactly {sorted(expected_keys)} for {schema} — extra {extra}, missing {missing}; extra keys or natural-language-shaped contamination fail closed"
    for key in ("lane", "requirement_id", "decision", "rationale"):
        if not isinstance(doc[key], str) or not doc[key].strip():
            return None, f"command {key} missing or not a non-empty string — malformed commands fail closed"
    if not isinstance(doc["affected_rows"], list) or any(not isinstance(r, str) for r in doc["affected_rows"]):
        return None, "command affected_rows must be a list of row-id strings — cross-row effects are part of the human-decided content, never machinery-invented"
    if schema == COMMAND_SCHEMA_V1:
        # v1 carries the human-typed exact domain restriction and is exactly
        # the narrow_domain command shape — a v1 command whose decision is
        # anything else is a schema/decision mismatch and fails closed
        if doc["decision"] != "narrow_domain":
            return None, f"command schema {COMMAND_SCHEMA_V1} requires decision exactly 'narrow_domain' — schema/decision mismatches fail closed"
        import narrow_domain as nd  # local import — scripts dir layout

        shape_problems = nd.validate_domain_restriction(doc["domain_restriction"])
        if shape_problems:
            return None, "command domain_restriction malformed: " + "; ".join(shape_problems)
    if schema == COMMAND_SCHEMA_V2:
        # v2 carries the human-typed exact revised clauses and is exactly the
        # reformulate command shape — a v2 command whose decision is anything
        # else is a schema/decision mismatch and fails closed
        if doc["decision"] != "reformulate":
            return None, f"command schema {COMMAND_SCHEMA_V2} requires decision exactly 'reformulate' — schema/decision mismatches fail closed"
        import reformulate as rf  # local import — scripts dir layout

        shape_problems = rf.validate_revised_clauses(doc["revised_clauses"])
        if shape_problems:
            return None, "command revised_clauses malformed: " + "; ".join(shape_problems)
    return doc, None


def expected_api_endpoint(url: str):
    """Re-derive the pinned API endpoint from the canonical html URL
    coordinates. Returns None when the URL is not a canonical target —
    callers treat that as fail-closed, never as a pass."""
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/issues/(\d+)#issuecomment-(\d+)", url or "")
    if m:
        owner, repo, _issue, cid = m.groups()
        return f"repos/{owner}/{repo}/issues/comments/{cid}"
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)#pullrequestreview-(\d+)", url or "")
    if m:
        owner, repo, pr, rid = m.groups()
        return f"repos/{owner}/{repo}/pulls/{pr}/reviews/{rid}"
    return None


def validate_event(event: object, *, policy: dict) -> list[str]:
    """Validate the pinned external-event record shape and authorization.
    Returns problems; empty means the event record is shape-valid and the
    actor is authorized. Does NOT validate the decision's lane/row/packet
    binding — that is validate_decision's job."""
    problems: list[str] = []
    if not isinstance(event, dict):
        return ["event record top level is not an object — malformed shapes fail closed"]
    if event.get("schema") != EVENT_SCHEMA:
        problems.append(f"schema {event.get('schema')!r} — must be exactly {EVENT_SCHEMA!r}")

    prov = event.get("record_provenance")
    if not isinstance(prov, dict) or prov.get("kind") not in {"test-fixture", "retrieval-recorded"}:
        problems.append("record_provenance missing or kind outside {test-fixture, retrieval-recorded} — the record must declare honestly how it was obtained; undeclared provenance is never trusted")
    elif prov.get("kind") == "test-fixture" and not prov.get("explicitly_synthetic"):
        problems.append("test-fixture provenance without explicit synthetic marking — fixture records must never pose as real events")
    elif prov.get("kind") == "retrieval-recorded":
        ret = event.get("retrieval")
        required = {"api_endpoint", "response_sha256", "retrieved_at", "transport"}
        if not isinstance(ret, dict):
            problems.append("retrieval-recorded provenance without retrieval metadata — a record claiming live retrieval must bind how it was retrieved, fail closed")
        elif set(ret) != required:
            problems.append(f"retrieval metadata keys must be exactly {sorted(required)} — missing keys mean unverifiable provenance, extra keys risk smuggled truth claims, both fail closed")
        else:
            if not isinstance(ret["api_endpoint"], str) or not ret["api_endpoint"].startswith("repos/"):
                problems.append("retrieval api_endpoint missing or malformed — must be the pinned repos/... endpoint")
            else:
                nested = event.get("event") if isinstance(event.get("event"), dict) else {}
                event_url = nested.get("url") if isinstance(nested.get("url"), str) else ""
                expected = expected_api_endpoint(event_url)
                if expected is None:
                    problems.append("event url is not a canonical comment/review target — the endpoint cannot be re-derived, fail closed")
                elif ret["api_endpoint"] != expected:
                    problems.append(f"retrieval api_endpoint does not match the endpoint re-derived from the canonical url coordinates — endpoint substitution fails closed (expected {expected!r})")
            if not isinstance(ret["response_sha256"], str) or not HEX64.match(ret["response_sha256"]):
                problems.append("retrieval response_sha256 missing or malformed — the api response digest binding is mandatory")
            if not isinstance(ret["retrieved_at"], str) or not ret["retrieved_at"].strip():
                problems.append("retrieval retrieved_at missing — retrieval time is mandatory operational metadata")
            if not isinstance(ret["transport"], str) or not ret["transport"].strip():
                problems.append("retrieval transport missing — the transport must be declared honestly")

    ev = event.get("event")
    if not isinstance(ev, dict):
        problems.append("event object missing — malformed shapes fail closed")
        return problems
    kind = ev.get("kind")
    if kind not in {"github_issue_comment", "github_pr_review", "github_pr_approval"}:
        problems.append(f"event kind {kind!r} outside the pinned vocabulary")
    url = ev.get("url")
    if not isinstance(url, str) or not vdr._valid_provenance_url(url, kind):
        problems.append("event url missing or not a concrete github.com issue-comment/PR-review reference — floating or malformed references fail closed")
    actor = ev.get("actor")
    if not isinstance(actor, str) or not actor.strip():
        problems.append("event actor missing — actorless claims fail closed")
    else:
        why = actor_forbidden(actor, policy)
        if why:
            problems.append(f"actor {actor!r} rejected: {why}")
    body = ev.get("body")
    if not isinstance(body, str) or not body.strip():
        problems.append("event body missing — a decision exists only as structured content of the exact external text")
    else:
        bsha = ev.get("body_sha256")
        if not isinstance(bsha, str) or not HEX64.match(bsha):
            problems.append("body_sha256 missing or malformed — the pinned content digest is mandatory")
        elif hashlib.sha256(body.encode()).hexdigest() != bsha:
            problems.append("body digest mismatch — the pinned bytes differ from the recorded digest; edited bodies fail closed")

    # laundering scan over every string in the record
    def scan(node, path):
        if isinstance(node, str) and LAUNDERING.search(node):
            problems.append(f"approval-shaped laundering at {path} — decision events never carry correctness or approval claims")
        elif isinstance(node, dict):
            for k, v in node.items():
                scan(v, f"{path}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                scan(v, f"{path}[{i}]")
    scan(event, "event")
    return problems


def ingest_event(event: object, *, packet_bytes: bytes, open_rows: set[str], lane: str, row: str, policy: dict, all_rows: set[str] | None = None) -> dict:
    """Full offline ingestion: event validation -> structured command extraction
    -> decision-record construction and validation. Returns the ingestion
    artifact. Never touches any lane; application is a separate step."""
    base = {
        "schema": INGESTION_SCHEMA,
        "report_only": True,
        "external_event_chain_classification": (
            "the pinned event record is producer-declared/fixture evidence about an external event — offline "
            "validation verifies internal consistency and authorization policy, never the event's existence; "
            "retrieval metadata is recorded, not trusted"
        ),
    }
    problems = validate_event(event, policy=policy)
    if problems:
        return {**base, "status": "not_established", "problems": problems}

    ev = event["event"]
    cmd, problem = extract_command(ev["body"])
    if problem:
        return {**base, "status": "not_established", "problems": [problem]}
    record = {
        "schema": vdr.SCHEMA,
        "lane": cmd["lane"],
        "row": cmd["requirement_id"],
        "decision": cmd["decision"],
        "rationale": cmd["rationale"],
        "affected_rows": cmd["affected_rows"],
        # the human-typed exact restriction content, copied verbatim when the
        # command carries it — never machinery-derived, never interpreted
        **({"domain_restriction": dict(cmd["domain_restriction"])} if isinstance(cmd.get("domain_restriction"), dict) else {}),
        **({"revised_clauses": [dict(c) for c in cmd["revised_clauses"]]} if isinstance(cmd.get("revised_clauses"), list) else {}),
        "authority": {
            "class": "human-external",
            "provenance": {
                "kind": ev["kind"],
                "url": ev["url"],
                "actor": ev["actor"],
                "decision_text": ev["body"],
                "decision_text_sha256": ev["body_sha256"],
            },
        },
        # machinery-derived binding: the human does not type digests; the
        # machinery binds the decision to the exact packet bytes it answers.
        # retrieval-recorded events legitimately carry no binding — it is
        # derived here from the lane packet bytes. When the record supplies
        # one, it is validated as-is (staleness detection). Never part of
        # the human-authored content.
        # derive only when the key is absent or explicitly null — a present
        # but malformed/empty binding is never silently replaced; it flows
        # into validate_record and fails closed there
        "packet_binding": (
            event["packet_binding"] if isinstance(event, dict) and "packet_binding" in event and event["packet_binding"] is not None
            else {
                "packet_sha256": hashlib.sha256(packet_bytes).hexdigest(),
                "derivation": "machinery-derived-at-ingestion — bound to the lane packet bytes supplied at validation time",
            }
        ),
    }
    rec_problems = vdr.validate_record(record, packet_bytes=packet_bytes, open_rows=open_rows, lane=lane)
    if all_rows is not None:
        nonexistent = sorted(r for r in (cmd["affected_rows"] or []) if r not in all_rows)
        if nonexistent:
            rec_problems.append(f"affected_rows reference nonexistent rows {nonexistent} — the human-decided content must be faithful to the lane; silently dropping or inventing rows fails closed")
    elif cmd["affected_rows"]:
        rec_problems.append("affected_rows is non-empty but no lane row set was supplied — cross-row existence cannot be verified, fail closed")
    if cmd["lane"] != lane or cmd["requirement_id"] != row:
        rec_problems.append(f"structured command targets {cmd['lane']}/{cmd['requirement_id']} but ingestion was invoked for {lane}/{row} — cross-target decisions never apply")
    if rec_problems:
        return {**base, "status": "not_established", "problems": rec_problems}
    return {
        **base,
        "status": "validated",
        "decision_record": record,
        "boundary": (
            "a validated human decision is a business/domain decision record only — never approval, correctness, "
            "production or business adequacy, or semantic-equivalence evidence"
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", type=Path, required=True, help="pinned external-event record (offline — never fetched)")
    parser.add_argument("--packet", type=Path, required=True)
    parser.add_argument("--open-rows", default="")
    parser.add_argument("--lane", required=True)
    parser.add_argument("--row", required=True)
    parser.add_argument("--policy", type=Path, default=POLICY_PATH)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        event = strict_loads(args.event.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"schema": INGESTION_SCHEMA, "status": "not_established", "problems": [f"event record unreadable or ambiguous: {exc}"]}, indent=2))
        return 1
    try:
        policy = load_policy(args.policy)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        print(json.dumps({"schema": INGESTION_SCHEMA, "status": "not_established", "problems": [f"actor policy unusable: {exc}"]}, indent=2))
        return 1
    packet_bytes = args.packet.read_bytes() if args.packet.is_file() else None
    if packet_bytes is None:
        print(json.dumps({"schema": INGESTION_SCHEMA, "status": "not_established", "problems": ["packet bytes unavailable — digest binding is unverifiable, fail closed"]}, indent=2))
        return 1
    open_rows = {r.strip() for r in args.open_rows.split(",") if r.strip()}
    result = ingest_event(event, packet_bytes=packet_bytes, open_rows=open_rows, lane=args.lane, row=args.row, policy=policy)
    print(json.dumps({k: v for k, v in result.items() if k != "decision_record"}, indent=2))
    return 0 if result.get("status") == "validated" else 1


if __name__ == "__main__":
    sys.exit(main())
