"""I3b optional GitHub issue-comment retrieval adapter.

Retrieval-only network adapter boundary: this script fetches exactly one
GitHub issue-comment API object through ``gh api`` and writes the untouched
response bytes as a private write-once transport transcript. It never ingests,
captures, materializes, validates judgment content, attests, seals, or parses
verdict semantics. Retrieval metadata is transport evidence only, never proof
of humanity, independence, verdict truth, approval, correctness, adequacy, or
production acceptance.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_containment as ec  # noqa: E402

REPO_COMPONENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
COMMENT_ID_RE = re.compile(r"[1-9][0-9]*")
GH_TIMEOUT_SECONDS = 30
# Independent copy of the I3a transport cap: this adapter must not depend on
# or execute the offline ingestion core, but it must not permanently occupy a
# write-once path with bytes I3a can never ingest.
MAX_TRANSCRIPT_BYTES = 4194304


def _out(payload: dict) -> int:
    print(json.dumps(payload, sort_keys=True, separators=(",", ":")))
    return 0


def _error(reason: str) -> int:
    print(json.dumps({"status": "error", "reason": reason}, sort_keys=True, separators=(",", ":")))
    return 2


def validate_repo_name(repo: str) -> tuple[str | None, str | None, str | None]:
    """Validate OWNER/REPO as exactly two closed GitHub path components."""
    if not isinstance(repo, str) or not repo or "\x00" in repo or any(ch.isspace() for ch in repo):
        return None, None, "repository must be exactly OWNER/REPO"
    parts = repo.split("/")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return None, None, "repository must be exactly OWNER/REPO"
    owner, name = parts
    for component in (owner, name):
        if not REPO_COMPONENT_RE.fullmatch(component):
            return None, None, "repository components contain disallowed characters"
        if not component.strip("."):
            return None, None, "repository components must not be dots-only traversal"
    return owner, name, None


def validate_comment_id(comment_id: str) -> str | None:
    if not isinstance(comment_id, str) or COMMENT_ID_RE.fullmatch(comment_id) is None:
        return "comment id must match [1-9][0-9]*"
    return None


def build_gh_api_argv(gh_bin: str, owner: str, repo: str, comment_id: str) -> list[str]:
    return [gh_bin, "api", f"repos/{owner}/{repo}/issues/comments/{comment_id}"]


def run_gh_api(argv: list[str]) -> tuple[bytes | None, str | None]:
    """Invoke gh without a shell; never expose stderr or environment bytes."""
    try:
        proc = subprocess.run(argv, capture_output=True, timeout=GH_TIMEOUT_SECONDS, check=False)
    except subprocess.TimeoutExpired:
        return None, "gh api timed out"
    except (FileNotFoundError, PermissionError, OSError):
        return None, "gh executable unavailable or not executable"
    if proc.returncode != 0:
        return None, f"gh api exited nonzero ({proc.returncode})"
    return proc.stdout, None


def write_transcript(path: Path, transcript: bytes) -> str:
    """Write exact transcript bytes once, privately, or accept identical bytes."""
    return ec.write_bytes_once_or_identical(Path(path), transcript, private=True)


def cmd_fetch_issue_comment(args) -> int:
    owner, repo, problem = validate_repo_name(args.repo)
    if problem:
        return _error(problem)
    problem = validate_comment_id(args.comment_id)
    if problem:
        return _error(problem)
    if not isinstance(args.gh_bin, str) or not args.gh_bin or "\x00" in args.gh_bin:
        return _error("gh binary path must be non-empty")
    argv = build_gh_api_argv(args.gh_bin, owner, repo, args.comment_id)
    transcript, error = run_gh_api(argv)
    if error:
        return _error(error)
    if not transcript:
        return _error("gh api returned empty stdout")
    if len(transcript) > MAX_TRANSCRIPT_BYTES:
        return _error("gh api stdout exceeds transcript size cap")
    try:
        write_transcript(Path(args.transcript_out), transcript)
    except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError):
        return _error("transcript write failed fail-closed")
    return _out({
        "byte_count": len(transcript),
        "status": "transcript_fetched",
        "transcript_sha256": hashlib.sha256(transcript).hexdigest(),
    })


def build_parser():
    parser = argparse.ArgumentParser(description="I3b GitHub issue-comment retrieval adapter")
    sub = parser.add_subparsers(dest="command", required=True)
    fetch = sub.add_parser("fetch-issue-comment")
    fetch.add_argument("--repo", required=True)
    fetch.add_argument("--comment-id", required=True)
    fetch.add_argument("--transcript-out", required=True)
    fetch.add_argument("--gh-bin", default="gh")
    fetch.set_defaults(func=cmd_fetch_issue_comment)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
