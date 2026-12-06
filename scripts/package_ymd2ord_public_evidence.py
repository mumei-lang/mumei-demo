#!/usr/bin/env python3
"""Package the pinned public ymd2ord evidence and its consumer re-check."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = "docs/evidence-packs/ymd2ord/manifest.json"
FIXTURE = "scenarios/real_migration_ymd2ord"
DECISION = "proofs/human-decision-application/ymd2ord-r11"
SUPPORT_FILES = (
    "LICENSE",
    "scripts/agent_spec_quality_ymd2ord.py",
    "scripts/check_ymd2ord_golden_path.py",
    "scripts/evidence_edges.py",
    "scripts/producer_edge_metadata.py",
    "scripts/verify_ymd2ord_evidence.py",
)


def git(root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], cwd=root, capture_output=True, check=False
    )
    if result.returncode:
        raise ValueError(f"Git {args[0]} failed; ensure the pinned source commit is available")
    return result.stdout


def source_blobs(root: Path, source: str) -> dict[str, str]:
    if git(root, "cat-file", "-t", source) != b"commit\n":
        raise ValueError("source_commit is not a Git commit")
    paths = git(root, "ls-tree", "-rz", source, "--", FIXTURE, DECISION, *SUPPORT_FILES)
    blobs = {}
    for record in paths.split(b"\0"):
        if not record:
            continue
        header, name = record.decode("ascii").split("\t", 1)
        mode, kind, oid = header.split()
        if mode not in {"100644", "100755"} or kind != "blob":
            raise ValueError(f"bundle input is not a regular Git file: {name}")
        if not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part) and part not in {".", ".."}
                   for part in name.split("/")):
            raise ValueError(f"unsafe bundle path: {name}")
        blobs[name] = oid
    if not {*SUPPORT_FILES, f"{FIXTURE}/evidence/pack.json"} <= blobs.keys():
        raise ValueError("pinned source lacks the pack or its verifier scripts")
    return blobs


def build_bundle(root: Path, manifest_bytes: bytes) -> bytes:
    if b"\r" in manifest_bytes:
        raise ValueError("bundle manifest must use LF line endings")
    manifest = json.loads(manifest_bytes)
    if (not isinstance(manifest, dict) or set(manifest) != {"source_commit", "files"}
            or not isinstance(manifest["source_commit"], str)
            or not re.fullmatch(r"[0-9a-f]{40}", manifest["source_commit"])
            or not isinstance(manifest["files"], list)):
        raise ValueError("invalid ymd2ord bundle manifest")
    blobs = source_blobs(root, manifest["source_commit"])
    members = {MANIFEST: manifest_bytes}
    checked = set()
    for pin in manifest["files"]:
        if (not isinstance(pin, dict) or set(pin) != {"path", "sha256", "bytes", "git_blob_sha"}
                or not isinstance(pin["path"], str)):
            raise ValueError("invalid ymd2ord bundle file pin")
        path = pin["path"]
        if path not in blobs or path in checked:
            raise ValueError(f"unexpected or duplicate bundle path: {path}")
        oid = blobs[path]
        payload = git(root, "cat-file", "blob", oid)
        if (type(pin["bytes"]) is not int or len(payload) != pin["bytes"]
                or hashlib.sha256(payload).hexdigest() != pin["sha256"]
                or oid != pin["git_blob_sha"]):
            raise ValueError(f"bundle pin mismatch: {path}")
        members[path] = payload
        checked.add(path)
    if checked != blobs.keys():
        raise ValueError("manifest does not cover every file in the pinned bundle")

    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        for name, payload in sorted(members.items()):
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, payload)
    return output.getvalue()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="Write the ZIP to a new path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        archive = build_bundle(ROOT, (ROOT / MANIFEST).read_bytes())
        with args.output.open("xb") as handle:
            handle.write(archive)
    except (OSError, ValueError) as exc:
        print(f"ymd2ord public bundle: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
