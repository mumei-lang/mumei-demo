"""phase-1 schema registry tests — inventory integrity, never enforcement."""
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_schema_registry as bsr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def test_registry_covers_every_scanned_schema_literal():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    scanned = bsr.scan_schemas()
    ids = {e["id"] for e in registry["entries"]}
    assert ids == set(scanned), f"registry/scanned mismatch: missing={set(scanned) - ids} extra={ids - set(scanned)}"


def test_no_duplicate_schema_strings():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    ids = [e["id"] for e in registry["entries"]]
    assert len(ids) == len(set(ids)), "duplicate schema string — the round-4 defect class"


def test_status_vocabulary_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    for e in registry["entries"]:
        assert e["status"] in {"active", "deprecated", "frozen"}, e


def test_semantic_copy_layout_spec_digest_bound():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entry = next(e for e in registry["entries"] if e["id"] == "mumei-demo.iteration2-semantic-copy-measurement/v0")
    spec_bytes = (ROOT / entry["layout_spec"]).read_bytes()
    assert entry["layout_spec_sha256"] == hashlib.sha256(spec_bytes).hexdigest()


def test_regeneration_is_byte_deterministic():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    rebuilt = bsr.build_registry()
    assert json.dumps(rebuilt, indent=1, sort_keys=True) + "\n" == (ROOT / "schemas" / "registry.json").read_text()
