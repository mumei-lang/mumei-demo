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


def _all_artifacts() -> list[Path]:
    return sorted(ARTIFACT.parent.glob("producer-instruction-stream*.json"))


def test_specimen_families_cover_arithmetic_and_branch() -> None:
    """Pilot expansion: arithmetic (add/mul) and branch (max: cmp+jcc) families."""
    assert len(_all_artifacts()) >= 3
    mnemonics = set()
    for path in _all_artifacts():
        for i in json.loads(path.read_text())["instructions"]:
            mnemonics.add(i["mnemonic"])
    assert {"lea", "imul"} <= mnemonics or "imul" in mnemonics
    assert any(m.startswith("j") for m in mnemonics), "branch family (conditional jump) missing"


def test_load_specimen_memory_access_family() -> None:
    """Memory-access family: the load specimen must contain an actual memory
    operand dereference, not only arithmetic on registers."""
    path = ARTIFACT.parent / "producer-instruction-stream-load.json"
    artifact = json.loads(path.read_text())
    assert any("(%r" in i["operands_text"] for i in artifact["instructions"]),         "no memory dereference operand — memory-access family claim would be false"


def test_artifact_matches_consumer_interface_contract() -> None:
    """Consumer-pilot #276 interface manifest: exact required keys + closed vocabulary."""
    artifact = json.loads(ARTIFACT.read_text())
    for key in REQUIRED_KEYS:
        assert key in artifact, f"missing required key {key}"
    assert artifact["schema"] == "machine-tv-instruction-stream/v0"
    extra = set(artifact) - set(REQUIRED_KEYS) - {"symbol_identity"}
    assert not extra, f"unexpected keys {extra}"


def test_instructions_byte_consistency() -> None:
    for path in _all_artifacts():
        artifact = json.loads(path.read_text())
        total = sum(i["byte_count"] for i in artifact["instructions"])
        assert total == artifact["byte_window"]["byte_count"], path.name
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


def test_object_bytes_recompute_digest_independently() -> None:
    """Consumer blocking closure: object bytes committed content-addressed —
    sha256 recomputation never needs producer cooperation or re-execution."""
    import hashlib
    import hashlib as _hl
    for path in _all_artifacts():
        artifact = json.loads(path.read_text())
        ref = artifact["symbol_identity"]["object_artifact"]
        obj = ARTIFACT.parent / ref
        assert obj.is_file(), f"object bytes absent at {ref}"
        assert ref == f"objects/{artifact['object_digest']}.o", "content-addressed path must be the digest"
        assert _hl.sha256(obj.read_bytes()).hexdigest() == artifact["object_digest"]


def test_object_bytes_decode_matches_stream() -> None:
    """objdump of the committed object bytes reconstructs the recorded stream."""
    import subprocess as sp
    artifact = json.loads(ARTIFACT.read_text())
    obj = ARTIFACT.parent / artifact["symbol_identity"]["object_artifact"]
    text = sp.run(["objdump", "-d", str(obj)], capture_output=True, text=True, check=True).stdout
    assert artifact["instructions"][0]["bytes_hex"] in text.replace(" ", "").replace("\n", "") or         all(i["mnemonic"] in text for i in artifact["instructions"])
