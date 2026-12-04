"""Live retrieval of external decision events into pinned records (mumei-demo#563 slice).

Read-only retrieval machinery: given a canonical GitHub issue-comment or
PR-review URL, fetch the event through the GitHub API and emit a pinned
``mumei-demo.external-decision-event/v0`` record that the offline ingestion
machinery (#560) can consume.

Hard boundaries, machine-enforced:

- RETRIEVAL ONLY. This script never judges decision validity, actor
  authority, or target selection — that is the offline ingestion
  validator's job. It fetches bytes and binds them honestly.
- A retrieval record is NOT proof of external truth: it records that at
  retrieval time the API returned these bytes for this endpoint. Downstream
  consumers must keep classifying the chain as retrieval-recorded,
  producer-declared evidence — never independent verification.
- No secrets in any output: authentication is delegated to the `gh` CLI or
  the caller's environment; token values never enter arguments, stdout, or
  artifacts.
- Deterministic normalization: the emitted record is byte-stable for the
  same API bytes except for the operational `retrieval` section
  (retrieved_at), which is separated from the decision-bearing content.
- Writes are atomic (temp file + rename) and never overwrite without an
  explicit --overwrite flag.
- CI and tests never touch the network: transports are injectable and the
  test suite uses recorded/fake responses only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import ingest_human_decision as ihd  # noqa: E402

EVENT_SCHEMA = "mumei-demo.external-decision-event/v0"
HEX64 = re.compile(r"^[0-9a-f]{64}$")


def parse_canonical_url(url: str) -> dict | None:
    """Parse a canonical html URL into its API coordinates. Only concrete
    issue-comment and PR-review urls are retrievable — anything else is
    unsupported, never guessed at."""
    if not isinstance(url, str):
        return None
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/issues/(\d+)#issuecomment-(\d+)", url)
    if m:
        owner, repo, _issue, cid = m.groups()
        return {
            "kind": "github_issue_comment",
            "owner": owner, "repo": repo,
            "api_endpoint": f"repos/{owner}/{repo}/issues/comments/{cid}",
            "event_id": cid,
        }
    m = re.fullmatch(r"https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9_.-]+)/pull/(\d+)#pullrequestreview-(\d+)", url)
    if m:
        owner, repo, pr, rid = m.groups()
        return {
            "kind": "github_pr_review",
            "owner": owner, "repo": repo,
            "api_endpoint": f"repos/{owner}/{repo}/pulls/{pr}/reviews/{rid}",
            "event_id": rid,
        }
    return None


def gh_api_transport(endpoint: str) -> bytes:
    """Live transport through the gh CLI — authentication lives in gh's own
    config; no token value ever passes through this process's output."""
    proc = subprocess.run(
        ["gh", "api", endpoint],
        capture_output=True, timeout=60, check=False,
    )
    if proc.returncode != 0:
        raise RetrievalError(f"api request failed for {endpoint} (status unavailable or error — detail not echoed to avoid leaking transport metadata)")
    return proc.stdout


class RetrievalError(Exception):
    pass


def normalize_response(raw: bytes, coords: dict) -> dict:
    """Validate and normalize one API response into the decision-bearing
    fields. Strict json, object shape, identity consistency with the
    canonical URL coordinates — any deviation fails closed."""
    try:
        doc = ihd.strict_loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise RetrievalError(f"api response is not utf-8 — possibly an html error page or redirect: {type(exc).__name__}") from exc
    except ihd.DuplicateKeyError as exc:
        raise RetrievalError(f"api response contains duplicate keys ({exc}) — ambiguous payloads fail closed") from exc
    except json.JSONDecodeError as exc:
        raise RetrievalError(f"api response is not json — possibly an html error page or redirect: {exc}") from exc
    if not isinstance(doc, dict):
        raise RetrievalError("api response is not an object — malformed shapes fail closed")
    # deleted/missing events surface as error payloads without the identity fields
    if "message" in doc and "id" not in doc:
        raise RetrievalError("api returned an error payload — the event is missing, deleted, or outside the expected repo")
    html_url = doc.get("html_url")
    if not isinstance(html_url, str):
        raise RetrievalError("response html_url missing — the event cannot be canonically identified")
    rid = doc.get("id")
    if not isinstance(rid, int) or str(rid) != coords["event_id"]:
        raise RetrievalError(f"response id {rid!r} does not match the canonical url id {coords['event_id']!r} — wrong event fails closed")
    user = doc.get("user")
    if not isinstance(user, dict) or not isinstance(user.get("login"), str) or not user["login"].strip():
        raise RetrievalError("response author missing or malformed — actorless events fail closed")
    body = doc.get("body")
    if not isinstance(body, str) or not body.strip():
        raise RetrievalError("response body missing or empty — there is no decision content to bind")
    return {
        "html_url": html_url,
        "author": user["login"],
        "body": body,
    }


def build_event_record(coords: dict, normalized: dict, raw: bytes, *, retrieved_at: str) -> dict:
    body_bytes = normalized["body"].encode()
    return {
        "schema": EVENT_SCHEMA,
        "record_provenance": {
            "kind": "retrieval-recorded",
            "note": (
                "retrieval-recorded evidence: at retrieval time the GitHub API returned these bytes for this "
                "endpoint. This is producer-declared evidence about an external event — it never proves external "
                "truth or authority, and offline ingestion continues to classify it honestly"
            ),
        },
        "event": {
            "kind": coords["kind"],
            "url": normalized["html_url"],
            "actor": normalized["author"],
            "body": normalized["body"],
            "body_sha256": hashlib.sha256(body_bytes).hexdigest(),
        },
        "retrieval": {
            "api_endpoint": coords["api_endpoint"],
            "response_sha256": hashlib.sha256(raw).hexdigest(),
            "retrieved_at": retrieved_at,
            "transport": "github-api-read-only",
        },
    }


def atomic_write(path: Path, text: str, *, overwrite: bool) -> None:
    if path.exists() and not overwrite:
        raise RetrievalError(f"output {path} already exists — overwriting a pinned record requires the explicit --overwrite flag")
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".retrieval-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def retrieve(url: str, output: Path, *, transport=gh_api_transport, overwrite: bool = False, retrieved_at: str | None = None) -> dict:
    coords = parse_canonical_url(url)
    if coords is None:
        raise RetrievalError("url is not a concrete canonical github.com issue-comment or PR-review reference — unsupported or malformed targets fail closed")
    raw = transport(coords["api_endpoint"])
    normalized = normalize_response(raw, coords)
    if normalized["html_url"] != url:
        raise RetrievalError(f"response html_url {normalized['html_url']!r} diverges from the canonical url {url!r} — wrong repo/issue/pr or edited references fail closed")
    at = retrieved_at or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    record = build_event_record(coords, normalized, raw, retrieved_at=at)
    text = json.dumps(record, indent=2) + "\n"
    atomic_write(output, text, overwrite=overwrite)
    return record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True, help="canonical github.com issue-comment or PR-review url")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true", help="explicitly allow overwriting an existing pinned record")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        record = retrieve(args.url, args.output, overwrite=args.overwrite)
    except RetrievalError as exc:
        print(json.dumps({"status": "not_established", "problems": [str(exc)]}, indent=2))
        return 1
    print(json.dumps({
        "status": "retrieved",
        "output": str(args.output),
        "event_kind": record["event"]["kind"],
        "note": "retrieval only — decision validity and actor authority are judged by the offline ingestion machinery, never here",
    }, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
