#!/usr/bin/env python3
"""Update the pinned mumei-agent action commit across consumer surfaces.

Rewrites the immutable action commit pin in the known pin surfaces after
confirming the target commit exists upstream and carries the composite action
and artifact verifier. Workflow surfaces pin only the action `uses:` commit:
the artifact verifier revision is derived at runtime from the action's
`evidence_verifier_ref` output, so a manually reintroduced raw verifier URL
pin in a workflow surface is treated as drift and fails closed. A pin update
PR still needs consumer proof of the new pin's behavior in real CI before
merge; this script only performs the mechanical propagation.
"""
from __future__ import annotations

import argparse
import difflib
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PIN_SURFACES = (
    ".github/workflows/audit-action-consumer.yml",
    "templates/audit-only-starter/.github/workflows/mumei-audit.yml",
    "templates/payment-ledger-starter/.github/workflows/mumei-audit.yml",
    "templates/payment-ledger-starter/README.md",
    "docs/CI_REFERENCE.md",
    "tests/test_build_ci_evidence_pack.py",
    "tests/test_payment_starter_template.py",
)

REQUIRED_UPSTREAM_FILES = (
    ".github/actions/mumei-audit/action.yml",
    ".github/actions/mumei-audit/scripts/verify_audit_evidence_artifact.py",
)

SHA_RE = re.compile(r"^[0-9a-f]{40}$")
PIN_RE = re.compile(r"(?<![0-9a-f])([0-9a-f]{40})(?![0-9a-f])")
ACTION_PIN_RE = re.compile(r"mumei-audit@(?<![0-9a-f])([0-9a-f]{40})(?![0-9a-f])")
VERIFIER_PIN_RE = re.compile(
    r"raw\.githubusercontent\.com/mumei-lang/mumei-agent/([0-9a-f]{40})/"
    r"\.github/actions/mumei-audit/scripts/verify_audit_evidence_artifact\.py"
)
TIMEOUT = 20


class PinUpdateError(Exception):
    pass


def load_surface(root: Path, relative: str) -> str:
    path = root / relative
    if not path.is_file():
        raise PinUpdateError(f"pin surface is missing: {relative}")
    return path.read_text(encoding="utf-8")


WORKFLOW_SURFACES = (
    ".github/workflows/audit-action-consumer.yml",
    "templates/audit-only-starter/.github/workflows/mumei-audit.yml",
    "templates/payment-ledger-starter/.github/workflows/mumei-audit.yml",
)


def detect_current_pin(root: Path) -> str:
    """The single commit SHA pinned consistently across every surface, or fail closed.

    The canonical pin comes from the action `uses:` refs in the workflow surfaces,
    which must all agree. Workflow surfaces must not carry a manually pinned
    verifier raw URL: the verifier revision is derived from the action's own
    evidence_verifier_ref output at runtime, so a reintroduced manual verifier pin
    is a regression rather than a second pin to keep in sync. Every other surface
    must carry that same SHA at least once; a surface missing it is drift.
    """
    structured = []
    for relative in WORKFLOW_SURFACES:
        text = load_surface(root, relative)
        action_pins = set(ACTION_PIN_RE.findall(text))
        verifier_pins = set(VERIFIER_PIN_RE.findall(text))
        if len(action_pins) != 1:
            raise PinUpdateError(
                f"{relative} does not pin exactly one action commit "
                f"(action: {len(action_pins)}); refusing a drifted or partial state"
            )
        if verifier_pins:
            raise PinUpdateError(
                f"{relative} carries a manual verifier raw-URL pin; the verifier revision is "
                "derived from the action evidence_verifier_ref output and must not be pinned by hand"
            )
        structured.append((relative, action_pins.pop()))
    distinct = {sha for _, sha in structured}
    if len(distinct) != 1:
        detail = ", ".join(f"{rel}={sha[:12]}" for rel, sha in structured)
        raise PinUpdateError(f"workflow pin surfaces diverge; refusing to update ({detail})")
    pin = distinct.pop()
    for relative in PIN_SURFACES:
        if relative in WORKFLOW_SURFACES:
            continue
        if pin not in load_surface(root, relative):
            raise PinUpdateError(
                f"{relative} does not carry the canonical pin {pin[:12]}; refusing to update a drifted or partial state"
            )
    return pin


def fetch_status(url: str) -> int:
    request = urllib.request.Request(url, method="HEAD")
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            return response.status
    except urllib.error.HTTPError as error:
        return error.code
    except OSError as error:
        raise PinUpdateError(f"upstream existence check failed: {type(error).__name__}") from None


def verify_upstream_commit(sha: str) -> None:
    """Fail closed unless the commit resolves upstream with the action and verifier files.

    Uses the public raw content host rather than the rate-limited REST API: a 200 for
    a file at a 40-hex ref proves both that the commit resolves and that its tree
    carries the file. No token is required or used.
    """
    for required in REQUIRED_UPSTREAM_FILES:
        url = f"https://raw.githubusercontent.com/mumei-lang/mumei-agent/{sha}/{required}"
        status = fetch_status(url)
        if status == 404:
            raise PinUpdateError(
                f"commit {sha} does not resolve upstream or does not carry required file {required}"
            )
        if status != 200:
            raise PinUpdateError(f"upstream existence check failed: HTTP {status}")


def plan_updates(root: Path, old_sha: str, new_sha: str) -> dict[str, tuple[str, str]]:
    plan = {}
    for relative in PIN_SURFACES:
        original = load_surface(root, relative)
        if old_sha not in original:
            raise PinUpdateError(f"{relative} does not contain the detected pin {old_sha}")
        updated = original.replace(old_sha, new_sha)
        plan[relative] = (original, updated)
    return plan


def render_diff(plan: dict[str, tuple[str, str]]) -> str:
    chunks = []
    for relative, (original, updated) in plan.items():
        diff = difflib.unified_diff(
            original.splitlines(keepends=True),
            updated.splitlines(keepends=True),
            fromfile=f"a/{relative}",
            tofile=f"b/{relative}",
        )
        chunks.append("".join(diff))
    return "".join(chunks)


def check_consistency(root: Path) -> str:
    """Verify every surface pins one identical SHA with matching action/verifier pins."""
    return detect_current_pin(root)


def run(args: argparse.Namespace, root: Path) -> int:
    new_sha = args.sha
    if new_sha is not None and not SHA_RE.fullmatch(new_sha):
        print("error: target must be a full lowercase 40-hex commit SHA", file=sys.stderr)
        return 2
    try:
        if args.check:
            pin = check_consistency(root)
            print(f"pin consistency check passed: all surfaces pin {pin}")
            return 0
        old_sha = detect_current_pin(root)
        if new_sha == old_sha:
            print(f"error: target pin {new_sha} is already the current pin", file=sys.stderr)
            return 2
        verify_upstream_commit(new_sha)
        plan = plan_updates(root, old_sha, new_sha)
        if args.dry_run:
            sys.stdout.write(render_diff(plan))
            print(f"dry-run: would update {len(plan)} surfaces from {old_sha} to {new_sha}; no files changed")
            return 0
        for relative, (_original, updated) in plan.items():
            (root / relative).write_text(updated, encoding="utf-8")
        for relative in PIN_SURFACES:
            if old_sha in load_surface(root, relative):
                raise PinUpdateError(f"old pin {old_sha[:12]} still present in {relative} after update")
        final = check_consistency(root)
        if final != new_sha:
            raise PinUpdateError(f"post-update consistency check failed: surfaces pin {final}")
        print(f"updated {len(plan)} pin surfaces from {old_sha} to {new_sha}")
        print("reminder: a pin update PR must prove the new pin's behavior in real consumer CI before merge")
        return 0
    except PinUpdateError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sha", nargs="?", help="target full 40-hex mumei-agent commit SHA")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="print the unified diff without writing files")
    mode.add_argument("--check", action="store_true",
                      help="verify pin consistency only; no network access, no writes")
    parser.add_argument("--repo-root", default=str(REPO_ROOT), help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.check and not args.sha:
        print("error: a target SHA is required unless --check is given", file=sys.stderr)
        return 2
    if args.check and args.sha:
        print("error: --check does not take a target SHA", file=sys.stderr)
        return 2
    return run(args, Path(args.repo_root).resolve())


if __name__ == "__main__":
    sys.exit(main())
