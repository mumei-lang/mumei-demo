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


def test_every_layout_spec_digest_is_bound_to_current_bytes():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    mismatches = []
    for entry in registry["entries"]:
        if entry["layout_spec"] is None:
            continue
        spec_bytes = (ROOT / entry["layout_spec"]).read_bytes()
        if entry["layout_spec_sha256"] != hashlib.sha256(spec_bytes).hexdigest():
            mismatches.append(entry["id"])
    assert mismatches == []


def test_regeneration_is_byte_deterministic():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    rebuilt = bsr.build_registry()
    assert json.dumps(rebuilt, indent=1, sort_keys=True) + "\n" == (ROOT / "schemas" / "registry.json").read_text()


def test_lane_c_cache_policy_registration_exact():
    registry = json.loads((ROOT / "schemas" / "registry.json").read_text())
    entries = {e["id"]: e for e in registry["entries"]}
    entry = entries["mumei-demo.lane-c-cache-policy/v0"]
    assert entry["layout_spec"] == "docs/schemas/lane-c-cache-policy-v0.md"
    assert entry["status"] == "active"
    assert entry["layout_spec_sha256"] == hashlib.sha256((ROOT / entry["layout_spec"]).read_bytes()).hexdigest()
    assert set(entry["owner"]) == {
        "scripts/build_schema_registry.py",
        "docs/analysis/evidence/lane-c-round5-2026-12-10/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/cache-policy.json",
    }


def test_lane_c_cache_policy_layout_spec_boundary():
    text = " ".join((ROOT / "docs/schemas/lane-c-cache-policy-v0.md").read_text().split())
    for phrase in [
        "producer-generated operational metadata only",
        "not independent proof of process inheritance",
        "Two exact key sets are valid",
        "No other keys are permitted",
        "never contain API keys",
        "runtime correctness",
    ]:
        assert phrase in text


def test_lane_c_cache_policy_committed_artifacts_match_documented_shapes():
    common = {
        "schema", "recorded_at", "mumei_demo_commit", "mumei_agent_commit",
        "mumei_spec_cache_dir_present", "mumei_spec_cache_dir_empty",
        "cache_disabled_by_empty_value", "load_dotenv_override_true_absent",
        "code_to_spec_blob", "config_blob", "spec_cache_schema_version",
    }
    current = common | {"dotenv_absent_in_mumei_agent_checkout", "resolved_model_endpoint_match"}
    legacy = common | {"post_amendment_regeneration"}
    paths = [
        "docs/analysis/evidence/lane-c-round5-2026-12-10/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-post-change-2026-12-11/cache-policy.json",
        "docs/analysis/evidence/lane-c-provenance-live-schema-v2-2026-12-11/cache-policy.json",
    ]
    seen = set()
    variant_counts = {"current": 0, "legacy": 0}
    for rel in paths:
        data = json.loads((ROOT / rel).read_text())
        keys = set(data)
        assert keys == current or keys == legacy
        seen.add(frozenset(keys))
        variant_counts["current" if keys == current else "legacy"] += 1
        assert data["schema"] == "mumei-demo.lane-c-cache-policy/v0"
        assert type(data["spec_cache_schema_version"]) is int
        for key in ["mumei_demo_commit", "mumei_agent_commit", "code_to_spec_blob", "config_blob"]:
            assert len(data[key]) == 40 and all(c in "0123456789abcdef" for c in data[key])
        if keys == current:
            assert type(data["dotenv_absent_in_mumei_agent_checkout"]) is bool
            assert type(data["resolved_model_endpoint_match"]) is bool
        else:
            assert type(data["post_amendment_regeneration"]) is str and data["post_amendment_regeneration"]
        for key in [
            "mumei_spec_cache_dir_present", "mumei_spec_cache_dir_empty",
            "cache_disabled_by_empty_value", "load_dotenv_override_true_absent",
        ]:
            assert type(data[key]) is bool
    assert seen == {frozenset(current), frozenset(legacy)}
    assert variant_counts == {"current": 3, "legacy": 1}
