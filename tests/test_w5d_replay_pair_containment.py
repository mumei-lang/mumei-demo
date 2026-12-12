"""W5d2 containment tests for fixed replay JSON+Markdown pairs."""
from __future__ import annotations

import copy
import hashlib
import json
import os
import sys
import threading
import time
from datetime import datetime as real_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import pytest  # noqa: E402

import run_boundary_replay as br  # noqa: E402
import run_native_replay as nr  # noqa: E402
from scripts import evidence_containment as ec  # noqa: E402

FROZEN_ISO = "2026-12-13T00:00:00Z"
BOUNDARY_JSON_PIN = (784, "70911b710722fbbe776582d79499e5ed978a5d6b5d2b5893aa3880da43a9458d")
BOUNDARY_MD_PIN = (490, "35499d00a87d0acd91ebc83acfc903935d5b851438d9b61cb82484e6a5e0fdf4")
NATIVE_JSON_PIN = (1205, "15a6bc26da410af5c8f3531c38942192d7978274c898c385d3d5932a52266d46")
NATIVE_MD_PIN = (1967, "b4e7c49fa5cff9c4e77af4b5d18f6884f34d767b4c99da6d8327833b8b9094e1")


class FrozenDateTime(real_datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 13, tzinfo=tz)


BOUNDARY_ROW = {
    "case": "PY01-D08",
    "input": "n1",
    "values": {"label": "p1:p2"},
    "ensures": "result == label",
    "native": {"model_result": "p2", "observed": "subcategory -> p2"},
    "free_result": {"outcome": "refuted", "status": "failed"},
    "constant_result": {"outcome": "proven", "status": "success"},
    "classification": "admits",
}


def zero_unresolved() -> dict:
    return {"unsupported": 0, "inconclusive": 0, "environment_failure": 0, "budget_exhausted": 0}


def zero_measurement() -> dict:
    return {
        "seconds": 0.0,
        "timed_calls": 0,
        "expected_calls": 0,
        "budget_seconds": 0.0,
        "budgeted_calls": 0,
    }


def native_collect_fixture() -> dict:
    return {
        "reference": [],
        "witnesses": [],
        "ports": [],
        "summary": {
            "reference": {"inputs": 0, "agree": 0, "cases": 0},
            "witnesses": {},
            "ports": {},
            "unresolved": {
                "reference": zero_unresolved(),
                "witness_references": zero_unresolved(),
                "llm_ports": zero_unresolved(),
            },
            "measurement": {
                "reference": zero_measurement(),
                "witness_references": zero_measurement(),
                "llm_ports": zero_measurement(),
            },
        },
    }


def digest_and_size(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def invoke_boundary_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output_root: Path | None = None) -> tuple[Path, Path]:
    root = output_root or tmp_path
    result = root / "boundary_replay.json"
    markdown = root / "BOUNDARY_REPLAY.md"
    monkeypatch.setattr(br, "RESULT_PATH", result)
    monkeypatch.setattr(br, "MARKDOWN_PATH", markdown)
    monkeypatch.setattr(br.rb, "load_cases", lambda: ([], []))
    monkeypatch.setattr(br, "load_boundaries", lambda _cases, _only: [])
    monkeypatch.setattr(br, "run_boundaries", lambda *_args: [copy.deepcopy(BOUNDARY_ROW)])
    monkeypatch.setattr(br.rb, "verifier_identity", lambda _bin: {"version": "fixture-verifier"})
    monkeypatch.setattr(br, "boundary_case_hashes", lambda _boundaries: {})
    monkeypatch.setattr(br, "boundary_hashes", lambda _boundaries: {})
    monkeypatch.setattr(br, "drivers_hash", lambda: "0" * 64)
    monkeypatch.setattr(br, "specimen_hashes", lambda _boundaries: {})
    monkeypatch.setattr(br, "datetime", FrozenDateTime)
    assert br.main(["--mumei-bin", "fixture-mumei"]) == 0
    return result, markdown


def invoke_native_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output_root: Path | None = None) -> tuple[Path, Path]:
    root = output_root or tmp_path
    result = root / "native_replay.json"
    markdown = root / "REPLAY.md"
    monkeypatch.setattr(nr, "RESULT_PATH", result)
    monkeypatch.setattr(nr, "REPLAY_MD", markdown)
    monkeypatch.setattr(nr.rb, "load_cases", lambda: ([], []))
    monkeypatch.setattr(nr, "collect", lambda *_args: copy.deepcopy(native_collect_fixture()))
    monkeypatch.setattr(nr, "drivers_hash", lambda: "1" * 64)
    monkeypatch.setattr(nr, "specimen_hashes", lambda _cases: {})
    monkeypatch.setattr(nr, "input_hashes", lambda: {})
    monkeypatch.setattr(nr, "datetime", FrozenDateTime)
    assert nr.main(["--mumei-bin", "fixture-mumei"]) == 0
    return result, markdown


def legacy_pair_oracle(primary: Path, primary_bytes: bytes, secondary: Path, secondary_bytes: bytes) -> None:
    """Pre-migration direct-write pattern as a proof-of-hole oracle."""
    primary.write_bytes(primary_bytes)
    secondary.write_bytes(secondary_bytes)


def test_pair_clean_bytes_are_exact_and_ordered(tmp_path):
    primary = tmp_path / "result.json"
    secondary = tmp_path / "RESULT.md"
    primary.write_bytes(b'{"old":1}\n')
    secondary.write_bytes(b"old markdown\n")
    assert ec.atomic_replace_pair_best_effort(primary, b'{"new":1}\n', secondary, b"new markdown\n") == "written"
    assert primary.read_bytes() == b'{"new":1}\n'
    assert secondary.read_bytes() == b"new markdown\n"


@pytest.mark.parametrize("target", ["primary", "secondary"])
def test_pair_symlink_preflight_modifies_neither_file(tmp_path, target):
    primary = tmp_path / "result.json"
    secondary = tmp_path / "RESULT.md"
    victim = tmp_path / f"{target}-victim"
    victim.write_bytes(b"victim\n")
    link = tmp_path / ("result-link" if target == "primary" else "markdown-link")
    link.symlink_to(victim)
    primary_path = link if target == "primary" else primary
    secondary_path = link if target == "secondary" else secondary
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_replace_pair_best_effort(primary_path, b"new-primary\n", secondary_path, b"new-secondary\n")
    assert victim.read_bytes() == b"victim\n"
    assert not primary.exists()
    assert not secondary.exists()

    oracle_victim = tmp_path / f"oracle-{target}"
    oracle_victim.write_bytes(b"victim\n")
    oracle_link = tmp_path / f"oracle-link-{target}"
    oracle_link.symlink_to(oracle_victim)
    legacy_pair_oracle(oracle_link, b"oracle-primary\n", tmp_path / f"oracle-other-{target}", b"oracle-secondary\n")
    assert oracle_victim.read_bytes() == b"oracle-primary\n"


def test_pair_byte_identical_victim_behind_symlink_still_refused(tmp_path):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"new-primary\n")
    primary = tmp_path / "result.json"
    primary.symlink_to(victim)
    secondary = tmp_path / "RESULT.md"
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_replace_pair_best_effort(primary, b"new-primary\n", secondary, b"new-secondary\n")
    assert victim.read_bytes() == b"new-primary\n"
    assert not secondary.exists()


def test_pair_fifo_preflight_no_hang_and_neither_modified(tmp_path):
    fifo = tmp_path / "result.json"
    os.mkfifo(fifo)
    secondary = tmp_path / "RESULT.md"
    secondary.write_bytes(b"old markdown\n")
    result: list[object] = []

    def invoke():
        try:
            ec.atomic_replace_pair_best_effort(fifo, b"new-primary\n", secondary, b"new-secondary\n")
        except Exception as exc:  # noqa: BLE001 - exact type asserted below
            result.append(exc)

    thread = threading.Thread(target=invoke)
    thread.start()
    thread.join(timeout=1.0)
    assert not thread.is_alive()
    assert result and isinstance(result[0], ec.OverwriteConflict)
    assert secondary.read_bytes() == b"old markdown\n"


def test_pair_parent_symlink_preflight(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)
    secondary = tmp_path / "RESULT.md"
    secondary.write_bytes(b"old markdown\n")
    with pytest.raises(ec.SymlinkTargetRefused):
        ec.atomic_replace_pair_best_effort(link / "result.json", b"new-primary\n", secondary, b"new-secondary\n")
    assert not (outside / "result.json").exists()
    assert secondary.read_bytes() == b"old markdown\n"


def test_pair_secondary_write_fault_leaves_no_partial_and_primary_unwritten(tmp_path, monkeypatch):
    primary = tmp_path / "result.json"
    secondary = tmp_path / "RESULT.md"
    primary.write_bytes(b"old-primary\n")
    real_replace = os.replace
    calls = 0

    def fail_first_replace(src, dst):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise OSError("injected secondary replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_first_replace)
    with pytest.raises(OSError, match="injected secondary replace failure"):
        ec.atomic_replace_pair_best_effort(primary, b"new-primary\n", secondary, b"new-secondary\n")
    assert primary.read_bytes() == b"old-primary\n"
    assert not secondary.exists()


def test_pair_primary_fault_after_secondary_leaves_documented_mixed_state(tmp_path, monkeypatch):
    primary = tmp_path / "result.json"
    secondary = tmp_path / "RESULT.md"
    primary.write_bytes(b"old-primary\n")
    secondary.write_bytes(b"old-secondary\n")
    real_replace = os.replace
    calls = 0

    def fail_second_replace(src, dst):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise OSError("injected primary replace failure")
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", fail_second_replace)
    with pytest.raises(OSError, match="injected primary replace failure"):
        ec.atomic_replace_pair_best_effort(primary, b"new-primary\n", secondary, b"new-secondary\n")
    assert primary.read_bytes() == b"old-primary\n"
    assert secondary.read_bytes() == b"new-secondary\n"




@pytest.mark.parametrize("writer", ["boundary", "native"])
@pytest.mark.parametrize("target", ["json", "markdown"])
def test_writer_byte_identical_victim_behind_symlink_still_refused(tmp_path, monkeypatch, writer, target):
    invoke = invoke_boundary_fixture if writer == "boundary" else invoke_native_fixture
    json_name = "boundary_replay.json" if writer == "boundary" else "native_replay.json"
    markdown_name = "BOUNDARY_REPLAY.md" if writer == "boundary" else "REPLAY.md"
    reference = tmp_path / "reference"
    reference.mkdir()
    ref_json, ref_md = invoke(tmp_path, monkeypatch, reference)

    output = tmp_path / "output"
    output.mkdir()
    victim = tmp_path / f"victim-{writer}-{target}"
    expected = (ref_json if target == "json" else ref_md).read_bytes()
    victim.write_bytes(expected)
    target_path = output / (json_name if target == "json" else markdown_name)
    target_path.symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        invoke(tmp_path, monkeypatch, output)
    assert victim.read_bytes() == expected
    other = output / (markdown_name if target == "json" else json_name)
    assert not other.exists()

    oracle_victim = tmp_path / f"oracle-{writer}-{target}"
    oracle_victim.write_bytes(expected)
    oracle_link = tmp_path / f"oracle-link-{writer}-{target}"
    oracle_link.symlink_to(oracle_victim)
    before_mtime = oracle_victim.stat().st_mtime_ns
    time.sleep(0.01)
    legacy_pair_oracle(oracle_link, expected, tmp_path / f"oracle-other-{writer}-{target}", b"other\n")
    assert oracle_victim.read_bytes() == expected
    assert oracle_victim.stat().st_mtime_ns > before_mtime


@pytest.mark.parametrize("writer", ["boundary", "native"])
@pytest.mark.parametrize("target", ["json", "markdown"])
def test_writer_fifo_preflight_no_hang(tmp_path, monkeypatch, writer, target):
    invoke = invoke_boundary_fixture if writer == "boundary" else invoke_native_fixture
    json_name = "boundary_replay.json" if writer == "boundary" else "native_replay.json"
    markdown_name = "BOUNDARY_REPLAY.md" if writer == "boundary" else "REPLAY.md"
    output = tmp_path / "output"
    output.mkdir()
    fifo = output / (json_name if target == "json" else markdown_name)
    os.mkfifo(fifo)
    result: list[object] = []

    def call():
        try:
            invoke(tmp_path, monkeypatch, output)
        except Exception as exc:  # noqa: BLE001 - exact type asserted below
            result.append(exc)

    thread = threading.Thread(target=call)
    thread.start()
    thread.join(timeout=1.0)
    assert not thread.is_alive()
    assert result and isinstance(result[0], ec.OverwriteConflict)
    other = output / (markdown_name if target == "json" else json_name)
    assert not other.exists()


@pytest.mark.parametrize("writer", ["boundary", "native"])
def test_writer_parent_symlink_preflight(tmp_path, monkeypatch, writer):
    invoke = invoke_boundary_fixture if writer == "boundary" else invoke_native_fixture
    json_name = "boundary_replay.json" if writer == "boundary" else "native_replay.json"
    markdown_name = "BOUNDARY_REPLAY.md" if writer == "boundary" else "REPLAY.md"
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "linked-output"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ec.SymlinkTargetRefused):
        invoke(tmp_path, monkeypatch, link)
    assert not (outside / json_name).exists()
    assert not (outside / markdown_name).exists()


def test_pair_directory_collision_preflight(tmp_path):
    primary = tmp_path / "result.json"
    primary.mkdir()
    secondary = tmp_path / "RESULT.md"
    secondary.write_bytes(b"old markdown\n")
    with pytest.raises(ec.OverwriteConflict):
        ec.atomic_replace_pair_best_effort(primary, b"new-primary\n", secondary, b"new-secondary\n")
    assert primary.is_dir()
    assert secondary.read_bytes() == b"old markdown\n"


def test_boundary_writer_clean_fixture_bytes(tmp_path, monkeypatch):
    sibling = tmp_path / "sibling.bin"
    sibling.write_bytes(b"sibling-original")
    result, markdown = invoke_boundary_fixture(tmp_path, monkeypatch)
    assert sibling.read_bytes() == b"sibling-original"
    assert digest_and_size(result) == BOUNDARY_JSON_PIN
    assert digest_and_size(markdown) == BOUNDARY_MD_PIN
    doc = json.loads(result.read_text())
    assert result.read_bytes() == (json.dumps(doc, indent=2) + "\n").encode("utf-8")
    assert markdown.read_bytes() == br.render_markdown(doc).encode("utf-8")


def test_native_writer_clean_fixture_bytes(tmp_path, monkeypatch):
    result, markdown = invoke_native_fixture(tmp_path, monkeypatch)
    assert digest_and_size(result) == NATIVE_JSON_PIN
    assert digest_and_size(markdown) == NATIVE_MD_PIN
    doc = json.loads(result.read_text())
    assert result.read_bytes() == (json.dumps(doc, indent=1) + "\n").encode("utf-8")
    assert markdown.read_bytes() == nr.render_markdown(doc).encode("utf-8")


@pytest.mark.parametrize("writer", ["boundary", "native"])
def test_writer_json_symlink_preflight_modifies_neither_output(tmp_path, monkeypatch, writer):
    invoke = invoke_boundary_fixture if writer == "boundary" else invoke_native_fixture
    primary_name = "boundary_replay.json" if writer == "boundary" else "native_replay.json"
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim\n")
    (tmp_path / primary_name).symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        invoke(tmp_path, monkeypatch)
    assert victim.read_bytes() == b"victim\n"
    markdown_name = "BOUNDARY_REPLAY.md" if writer == "boundary" else "REPLAY.md"
    assert not (tmp_path / markdown_name).exists()


@pytest.mark.parametrize("writer", ["boundary", "native"])
def test_writer_markdown_symlink_preflight_modifies_neither_output(tmp_path, monkeypatch, writer):
    invoke = invoke_boundary_fixture if writer == "boundary" else invoke_native_fixture
    markdown_name = "BOUNDARY_REPLAY.md" if writer == "boundary" else "REPLAY.md"
    primary_name = "boundary_replay.json" if writer == "boundary" else "native_replay.json"
    victim = tmp_path / "victim.md"
    victim.write_bytes(b"victim\n")
    (tmp_path / markdown_name).symlink_to(victim)
    with pytest.raises(ec.SymlinkTargetRefused):
        invoke(tmp_path, monkeypatch)
    assert victim.read_bytes() == b"victim\n"
    assert not (tmp_path / primary_name).exists()


def test_check_still_detects_boundary_markdown_drift(tmp_path, monkeypatch):
    committed = json.loads((Path("proofs") / "boundary_replay.json").read_text())
    case_id = committed["rows"][0]["case"]
    boundary_entry = {
        "case": {
            "id": case_id,
            "dir": next(iter(committed["boundary_hashes"])).rsplit("/", 1)[0],
            "case_hash": committed["case_hashes"][case_id],
            "header": "",
            "prelude": "",
            "language": "python",
            "specimen": "fixture",
        },
        "path": tmp_path / "boundary.json",
        "inputs": [],
    }
    boundary_entry["path"].write_text("{}")
    monkeypatch.setattr(br, "boundary_case_hashes", lambda _selected: {case_id: committed["case_hashes"][case_id]})
    monkeypatch.setattr(br, "boundary_hashes", lambda _selected: committed["boundary_hashes"])
    monkeypatch.setattr(br, "drivers_hash", lambda: committed["drivers_hash"])
    monkeypatch.setattr(br, "specimen_hashes", lambda _selected: committed["specimen_hashes"])
    monkeypatch.setattr(br, "expected_row_keys", lambda _selected: [])
    monkeypatch.setattr(br, "MARKDOWN_PATH", tmp_path / "BOUNDARY_REPLAY.md")
    (tmp_path / "BOUNDARY_REPLAY.md").write_text("stale\n")
    assert any("BOUNDARY_REPLAY.md is out of date" in problem for problem in br.check(committed, [boundary_entry]))


def test_check_still_detects_native_markdown_drift(tmp_path, monkeypatch):
    committed = json.loads((Path("proofs") / "native_replay.json").read_text())
    cases, errors = nr.rb.load_cases()
    assert not errors
    monkeypatch.setattr(nr, "REPLAY_MD", tmp_path / "REPLAY.md")
    (tmp_path / "REPLAY.md").write_text("stale\n")
    assert any("REPLAY.md is out of date" in problem for problem in nr.check(committed, cases))
