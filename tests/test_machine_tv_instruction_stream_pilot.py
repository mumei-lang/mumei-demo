"""Machine-TV instruction-stream pilot tests — consumer interface contract conformance."""

import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ARTIFACT = REPO_ROOT / "evidence" / "machine-tv" / "producer-instruction-stream.json"

REQUIRED_KEYS = [
    "schema", "version", "object_digest", "byte_window", "isa_profile",
    "instructions", "outside_profile_reasons", "boundary",
]


def test_artifact_matches_consumer_interface_contract() -> None:
    """Consumer-pilot #276 interface manifest: exact required keys + closed vocabulary."""
    artifact = json.loads(ARTIFACT.read_text())
    for key in REQUIRED_KEYS:
        assert key in artifact, f"missing required key {key}"
    assert artifact["schema"] == "machine-tv-instruction-stream/v0"
    extra = set(artifact) - set(REQUIRED_KEYS) - {"symbol_identity"}
    assert not extra, f"unexpected keys {extra}"


def test_instructions_byte_consistency() -> None:
    artifact = json.loads(ARTIFACT.read_text())
    total = sum(i["byte_count"] for i in artifact["instructions"])
    assert total == artifact["byte_window"]["byte_count"]
    for i in artifact["instructions"]:
        assert len(i["bytes_hex"]) == i["byte_count"] * 2
        assert i["mnemonic"]


def test_boundary_verbatim_honest_scope() -> None:
    artifact = json.loads(ARTIFACT.read_text())
    assert "never translation correctness" in artifact["boundary"]
    assert "semantic equivalence" in artifact["boundary"]


def test_generator_end_to_end(tmp_path) -> None:
    mumei = Path("/tmp/it2-mumei-build/target/debug/mumei")
    if not mumei.is_file():
        import pytest
        pytest.skip("pinned executor not present in this environment")
    out = tmp_path / "stream.json"
    subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "generate_machine_tv_instruction_stream_pilot.py"),
         "--source", str(REPO_ROOT / "evidence" / "machine-tv" / "pilot_add.mm"),
         "--mumei-bin", str(mumei), "--output", str(out)],
        check=True, capture_output=True,
    )
    artifact = json.loads(out.read_text())
    assert artifact["schema"] == "machine-tv-instruction-stream/v0"
    assert len(artifact["instructions"]) >= 1
    committed = json.loads(ARTIFACT.read_text())
    assert artifact["object_digest"] == committed["object_digest"], "committed artifact drift — regenerate"
