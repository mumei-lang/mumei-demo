"""Prepare and validate offline maintainer decisions for supported release profiles."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import evidence_containment as ec
from human_intake import strict_json_bytes

PACKET_SCHEMA = "mumei-demo.release-decision-packet/v0"
SHEET_SCHEMA = "mumei-demo.release-decision-sheet/v0"
CURRENT_RELEASE = "v0.7.7"
V076_RELEASE = "v0.7.6"
LEGACY_RELEASE = "v0.7.5"
BOUNDARY = "Records a self-declared maintainer decision only; no release execution, signing, or production authority."
MAX_BYTES = 1 << 20
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}")
ID = re.compile(r"[a-z][a-z0-9-]{0,79}")
SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
REQUIRED_V075 = (
    ("maintainer-public-key", "Maintainer public key registration", "open"),
    ("first-release-signature", "First maintainer release signature", "open"),
    ("starlette-adjudication", "Starlette positive-control adjudication", "open"),
    ("werkzeug-adjudication", "Werkzeug positive-control adjudication", "open"),
    ("track-a-stage-1", "Track A stage 1 blinded human review", "open"),
    ("track-a-stage-2", "Track A stage 2 human adjudication", "open"),
    ("t7-c2", "T7 C2 private cohort and human verdicts", "not-measurable"),
    ("migration-p6", "Migration decision P6", "open"),
    ("migration-l3", "Migration decision L3", "open"),
    ("migration-l5", "Migration decision L5", "open"),
    ("migration-r7", "Migration decision R7", "open"),
    ("migration-r10", "Migration decision R10", "open"),
    ("ymd2ord-human-review", "Posting the separate ymd2ord human review", "open"),
)
REQUIRED_V076 = (
    ("track-a-stage-1", "Track A stage 1 blinded human review", "open"),
    ("track-a-stage-2", "Track A stage 2 human adjudication", "open"),
    ("t7-c2", "T7 C2 private cohort and human verdicts", "not-measurable"),
    ("live-sigsum", "Live Sigsum witnessing", "open"),
    ("production-acceptance", "Production acceptance", "open"),
)
REQUIRED_V077 = REQUIRED_V076
REQUIRED_BY_RELEASE = {
    LEGACY_RELEASE: REQUIRED_V075,
    V076_RELEASE: REQUIRED_V076,
    CURRENT_RELEASE: REQUIRED_V077,
}


def nonblocking_prerequisite_ids(release):
    if release in {V076_RELEASE, CURRENT_RELEASE}:
        return {item[0] for item in REQUIRED_BY_RELEASE[release]}
    return set()


class Invalid(ValueError):
    pass


def canonical_bytes(obj):
    return (json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False, indent=2) + "\n").encode("utf-8")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _keys(obj, keys, label):
    if not isinstance(obj, dict) or obj.keys() != keys:
        raise Invalid(f"{label}: expected exact fields")


def _list(value, label):
    if not isinstance(value, list):
        raise Invalid(f"{label}: expected an array")
    return value


def _match(value, pattern, label):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise Invalid(f"{label}: invalid identifier or digest")
    if pattern in (SHA1, SHA256) and not value.strip("0"):
        raise Invalid(f"{label}: zero digest is not a pin")
    return value


def validate_text(value, label):
    if (
        not isinstance(value, str) or not value.strip() or len(value) > 4000
        or "\x00" in value or any("\ud800" <= char <= "\udfff" for char in value)
    ):
        raise Invalid(f"{label}: expected non-blank text of at most 4000 characters")
    return value


def _context(obj, required):
    _keys(obj, {"target_repos", "automated_evidence", "additional_prerequisites"}, "context")
    targets = {}
    for row in _list(obj["target_repos"], "target_repos"):
        _keys(row, {"repo", "commit"}, "target repo")
        repo = _match(row["repo"], REPO, "target repo.repo").lower()
        if repo in targets:
            raise Invalid("duplicate target repo")
        targets[repo] = _match(row["commit"], SHA1, "target repo.commit")
    if "mumei-lang/mumei" not in targets:
        raise Invalid("target_repos must include mumei-lang/mumei")

    evidence = []
    refs = set()
    artifacts = {}
    for row in _list(obj["automated_evidence"], "automated_evidence"):
        _keys(row, {"task_id", "repo", "commit", "path", "sha256"}, "automated evidence")
        task = _match(row["task_id"], ID, "automated evidence.task_id")
        repo = _match(row["repo"], REPO, "automated evidence.repo").lower()
        commit = _match(row["commit"], SHA1, "automated evidence.commit")
        digest = _match(row["sha256"], SHA256, "automated evidence.sha256")
        path = row["path"]
        if (
            not isinstance(path, str) or not path or len(path) > 1024
            or ec.strict_relative_path_problem(path) or any(not char.isprintable() for char in path)
        ):
            raise Invalid("automated evidence.path must be a normalized repository-relative path")
        ref = (task, repo, commit, path)
        if ref in refs:
            raise Invalid("duplicate automated evidence reference")
        if artifacts.setdefault(ref[1:], digest) != digest:
            raise Invalid("conflicting automated evidence digest for the same pinned artifact")
        refs.add(ref)
        evidence.append({"task_id": task, "repo": repo, "commit": commit, "path": path, "sha256": digest})
    if not evidence:
        raise Invalid("at least one automated completion evidence reference is required")

    reserved_ids = {item[0] for item in required} | {"maintainer", "overall"}
    extra = {}
    for row in _list(obj["additional_prerequisites"], "additional_prerequisites"):
        _keys(row, {"id", "description"}, "additional prerequisite")
        ident = _match(row["id"], ID, "additional prerequisite.id")
        if ident in reserved_ids or ident in extra:
            raise Invalid("reserved or duplicate prerequisite id")
        extra[ident] = validate_text(row["description"], "additional prerequisite.description")
    return {
        "target_repos": [{"repo": repo, "commit": targets[repo]} for repo in sorted(targets)],
        "automated_evidence": sorted(evidence, key=lambda row: tuple(row[k] for k in ("task_id", "repo", "commit", "path"))),
        "additional_prerequisites": [{"id": ident, "description": extra[ident]} for ident in sorted(extra)],
    }


def _required(release):
    if not isinstance(release, str) or release not in REQUIRED_BY_RELEASE:
        raise Invalid("unsupported release profile")
    return REQUIRED_BY_RELEASE[release]


def build_packet(context, release=CURRENT_RELEASE):
    required = _required(release)
    context = _context(context, required)
    prerequisites = [{"id": ident, "description": description, "status": status} for ident, description, status in required]
    prerequisites.extend({**row, "status": "open"} for row in context["additional_prerequisites"])
    questions = [{"id": "maintainer", "prompt": "What maintainer name or handle are you recording under?"}]
    questions.extend({
        "id": row["id"],
        "prompt": f"{row['description']} ({row['status']}): accept explicitly as unresolved for this decision, or defer? Give a reason.",
        "choices": ["accept", "defer"],
    } for row in prerequisites)
    questions.append({
        "id": "overall", "prompt": f"Record the overall {release} decision: go or defer? Give a reason.",
        "choices": ["go", "defer"],
    })
    return {
        "schema": PACKET_SCHEMA, "release": release, "context": context,
        "prerequisites": prerequisites, "questions": questions, "boundary": BOUNDARY,
    }


def parse_packet(raw):
    obj = _parse(raw)
    _keys(obj, {"schema", "release", "context", "prerequisites", "questions", "boundary"}, "packet")
    if canonical_bytes(obj) != canonical_bytes(build_packet(obj["context"], obj["release"])):
        raise Invalid("packet does not match the fixed release context and question inventory")
    return obj


def _draft(packet, packet_raw):
    return {
        "schema": SHEET_SCHEMA,
        "release": packet["release"],
        "packet_sha256": _digest(packet_raw),
        "target_repos": packet["context"]["target_repos"],
        "automated_evidence": packet["context"]["automated_evidence"],
        "prerequisites": [{**row, "decision": None, "reason": None} for row in packet["prerequisites"]],
        "maintainer": None,
        "overall": {"decision": None, "reason": None},
        "boundary": BOUNDARY,
    }


def draft_sheet(packet_raw):
    return _draft(parse_packet(packet_raw), packet_raw)


def _check_decision(row, allowed, label):
    if row["decision"] not in allowed:
        raise Invalid(f"{label}: explicit {' or '.join(allowed)} required")
    validate_text(row["reason"], f"{label}.reason")


def validate_sheet(packet_raw, sheet_raw):
    packet = parse_packet(packet_raw)
    sheet = _parse(sheet_raw)
    expected = _draft(packet, packet_raw)
    _keys(sheet, expected.keys(), "sheet")
    for field in ("schema", "release", "packet_sha256", "target_repos", "automated_evidence", "boundary"):
        if canonical_bytes(sheet[field]) != canonical_bytes(expected[field]):
            raise Invalid(f"sheet.{field} does not match the pinned packet")
    validate_text(sheet["maintainer"], "maintainer")
    rows = _list(sheet["prerequisites"], "prerequisites")
    if len(rows) != len(expected["prerequisites"]):
        raise Invalid("sheet must answer every packet prerequisite exactly once")
    for row, reference in zip(rows, expected["prerequisites"], strict=True):
        _keys(row, reference.keys(), "prerequisite answer")
        if any(row[field] != reference[field] for field in ("id", "description", "status")):
            raise Invalid("missing, duplicate, out-of-order, or changed prerequisite")
        _check_decision(row, ("accept", "defer"), reference["id"])
    overall = sheet["overall"]
    _keys(overall, {"decision", "reason"}, "overall")
    _check_decision(overall, ("go", "defer"), "overall")
    if overall["decision"] == "go":
        nonblocking = nonblocking_prerequisite_ids(packet["release"])
        deferred_blockers = [
            row["id"] for row in rows
            if row["decision"] == "defer" and row["id"] not in nonblocking
        ]
        if deferred_blockers:
            raise Invalid("overall go cannot override a deferred prerequisite")


def _parse(raw):
    if not 0 < len(raw) <= MAX_BYTES:
        raise Invalid("input is empty or exceeds the byte limit")
    try:
        obj = strict_json_bytes(raw)
        canonical_bytes(obj)
        return obj
    except (ValueError, RecursionError) as exc:
        raise Invalid("input is not strict UTF-8 JSON") from exc


def _path(value):
    path = Path(value)
    if ".." in path.parts:
        raise Invalid("parent-directory traversal is refused")
    return path


def _read(value):
    path = _path(value)
    if ec.read_source_problem(path) is not None:
        raise Invalid("input must be a regular file with no symlink components")
    if path.stat().st_size > MAX_BYTES:
        raise Invalid("input exceeds the byte limit")
    return ec.closed_read_bytes(path)


def _write(value, obj):
    raw = canonical_bytes(obj)
    if len(raw) > MAX_BYTES:
        raise Invalid("output exceeds the byte limit")
    ec.write_bytes_once_or_identical(_path(value), raw, private=True)
    return _digest(raw)


def build_parser():
    parser = argparse.ArgumentParser(
        prog="release_decision_sheet.py", description="Prepare and validate a non-authorizing maintainer decision for a supported release profile.",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    packet = sub.add_parser("generate-packet", help="pin release inputs and emit unanswered questions")
    packet.add_argument("--context", required=True, help="operator-supplied target and evidence pins")
    packet.add_argument("--release", default=CURRENT_RELEASE, help="release profile (default: %(default)s; historical validation: v0.7.5, v0.7.6)")
    packet.add_argument("--out", required=True)
    draft = sub.add_parser("draft", help="emit a blank decision sheet bound to the exact packet bytes")
    draft.add_argument("--packet", required=True)
    draft.add_argument("--out", required=True)
    validate = sub.add_parser("validate", help="validate sheet structure and bindings; does not verify authority")
    validate.add_argument("--packet", required=True)
    validate.add_argument("--sheet", required=True)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        if args.command == "generate-packet":
            digest = _write(args.out, build_packet(_parse(_read(args.context)), args.release))
            result = {"status": "packet_generated", "packet_sha256": digest}
        elif args.command == "draft":
            raw = _read(args.packet)
            digest = _write(args.out, draft_sheet(raw))
            result = {"status": "draft_generated", "draft_sha256": digest}
        else:
            raw = _read(args.sheet)
            validate_sheet(_read(args.packet), raw)
            result = {"status": "valid", "sheet_sha256": _digest(raw), "boundary": BOUNDARY}
    except Invalid as exc:
        print(json.dumps({"status": "error", "reason": str(exc)}))
        return 1
    except (OSError, ec.UntrustedSourceRefused, ec.SymlinkTargetRefused, ec.OverwriteConflict):
        print(json.dumps({"status": "error", "reason": "release decision file failed containment or write-once checks"}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
