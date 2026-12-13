"""Build the layout-spec handoff for every registered schema."""

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

from build_schema_registry import REGISTRY_SCHEMA, SCHEMA_RE
from evidence_containment import (
    OverwriteConflict,
    SymlinkTargetRefused,
    UntrustedSourceRefused,
    atomic_replace_bytes,
    closed_read_bytes,
    strict_relpath,
    strict_relpath_prefixed,
)

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mumei-demo.layout-spec-manifest/v0"
REGISTRY_PATH = "schemas/registry.json"
MANIFEST_PATH = "schemas/layout-spec-manifest.json"
MANIFEST_SPEC = "docs/schemas/layout-spec-manifest-v0.md"
REGISTRY_KEYS = {"schema", "phase", "entries"}
ENTRY_KEYS = {"id", "owner", "layout_spec", "layout_spec_sha256", "status", "registered_at_commit"}
STATUSES = {"active", "deprecated", "frozen"}
SHA256_RE = re.compile(r"[0-9a-f]{64}")
COMMIT_RE = re.compile(r"[0-9a-f]{40}")


def _strict_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object key")
        result[key] = value
    return result


def _reject_number(_value):
    raise ValueError("registry JSON does not allow floating-point or non-finite numbers")


def _matches(pattern, value):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _registry_bindings(raw):
    registry = json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=_strict_object,
        parse_constant=_reject_number,
        parse_float=_reject_number,
    )
    if not isinstance(registry, dict) or registry.keys() != REGISTRY_KEYS:
        raise ValueError("registry must have exactly the v0 top-level keys")
    if registry["schema"] != REGISTRY_SCHEMA:
        raise ValueError("unexpected registry schema")
    if not isinstance(registry["phase"], str) or not registry["phase"].strip():
        raise ValueError("registry phase must be a nonblank string")
    if not isinstance(registry["entries"], list) or not registry["entries"]:
        raise ValueError("registry entries must be a nonempty array")

    bindings = {}
    for index, entry in enumerate(registry["entries"]):
        label = f"registry entry {index}"
        if not isinstance(entry, dict) or entry.keys() != ENTRY_KEYS:
            raise ValueError(f"{label}: expected exactly the v0 entry keys")
        schema_id = entry["id"]
        if not _matches(SCHEMA_RE, schema_id):
            raise ValueError(f"{label}: invalid schema ID")
        if schema_id in bindings:
            raise ValueError(f"{label}: duplicate schema ID {schema_id}")
        owners = entry["owner"]
        if (not isinstance(owners, list) or not owners
                or any(strict_relpath(owner) is None or not owner.isprintable() for owner in owners)
                or len(set(owners)) != len(owners)):
            raise ValueError(f"{label}: expected nonempty, unique repository-relative owner paths")
        if not isinstance(entry["status"], str) or entry["status"] not in STATUSES:
            raise ValueError(f"{label}: invalid status")
        if not _matches(COMMIT_RE, entry["registered_at_commit"]):
            raise ValueError(f"{label}: expected a full registration commit SHA")
        path = entry["layout_spec"]
        digest = entry["layout_spec_sha256"]
        if path is None and digest is None:
            bindings[schema_id] = (None, None)
            continue
        if (strict_relpath_prefixed(path, ("docs/",)) is None
                or not path.isprintable() or not path.endswith(".md")):
            raise ValueError(f"{label}: expected a pinned Markdown path under docs/")
        if not _matches(SHA256_RE, digest):
            raise ValueError(f"{label}: expected a lowercase SHA-256 layout spec pin")
        bindings[schema_id] = (path, digest)

    if SCHEMA not in bindings or bindings[SCHEMA][0] != MANIFEST_SPEC:
        raise ValueError("registry must bind the manifest schema to its canonical layout spec")
    return bindings


def build_manifest(root: Path, *, registry_bytes: bytes | None = None) -> bytes:
    if registry_bytes is None:
        registry_bytes = closed_read_bytes(root / REGISTRY_PATH)
    bindings = _registry_bindings(registry_bytes)
    specs = {}
    entries = []
    for schema_id, (path, expected_sha256) in sorted(bindings.items()):
        digest, byte_count = None, None
        if path is not None:
            if path not in specs:
                raw = closed_read_bytes(root / path)
                specs[path] = (hashlib.sha256(raw).hexdigest(), len(raw))
            digest, byte_count = specs[path]
            if digest != expected_sha256:
                raise ValueError(f"{schema_id}: layout spec digest mismatch for {path}")
        entries.append({
            "schema_id": schema_id,
            "layout_spec": path,
            "layout_spec_sha256": digest,
            "layout_spec_bytes": byte_count,
        })
    manifest = {
        "schema": SCHEMA,
        "registry": {
            "path": REGISTRY_PATH,
            "sha256": hashlib.sha256(registry_bytes).hexdigest(),
            "bytes": len(registry_bytes),
        },
        "entries": entries,
    }
    return (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Check the committed manifest without writing.")
    return parser


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    args = build_parser().parse_args(argv)
    output = root / MANIFEST_PATH
    try:
        manifest = build_manifest(root)
        if args.check:
            try:
                current = closed_read_bytes(output)
            except FileNotFoundError:
                current = None
            if current != manifest:
                print("layout spec manifest drift — run scripts/build_schema_registry.py",
                      file=sys.stderr)
                return 1
            print(f"layout spec manifest current: {MANIFEST_PATH}")
        else:
            atomic_replace_bytes(output, manifest)
            print(f"layout spec manifest written: {MANIFEST_PATH}")
    except (OSError, ValueError, RecursionError, UntrustedSourceRefused, SymlinkTargetRefused, OverwriteConflict) as exc:
        print(f"layout spec manifest rejected: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
