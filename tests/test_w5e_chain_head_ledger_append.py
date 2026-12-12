"""W5e containment tests for append-only execution-chain-head ledgers."""
from __future__ import annotations

import datetime as real_dt
import hashlib
import json
import os
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from scripts import publish_execution_chain_head as pub  # noqa: E402
from scripts.check_execution_chain import GENESIS, SCHEMA, entry_digest  # noqa: E402
from scripts.evidence_containment import (  # noqa: E402
    SymlinkTargetRefused,
    append_bytes_line,
)

FROZEN_ISO = "2026-12-13T00:00:00+00:00"
NO_LANE_PIN = (185, "6e344de65e57f41fba596fc1932fee56125b3f5208736e54da3dacca643bdcaa")
MIXED_LANE_PIN = (205, "0bbd72f09d0426f23519c31ed62435b325c545cbfb24c523e730be2a65907656")
DUPLICATE_TWO_PIN = (370, "ff5d03c981ea499bca65c4b96d7415800c71e48e21e2c141661711c5d7cd5b16")


def make_record(index: int, prev: str) -> dict:
    record = {
        "schema": SCHEMA,
        "prev_chain_digest": prev,
        "input_digest": hashlib.sha256(f"input-{index}".encode()).hexdigest(),
        "verdict_digest": hashlib.sha256(f"verdict-{index}".encode()).hexdigest(),
        "verifier_build": "mumei 0.7.1+policy1 test-fixture",
        "declared_at": f"2026-11-30T00:00:{index:02d}Z",
    }
    record["chain_digest"] = entry_digest(record)
    return record


def honest_chain(length: int = 2) -> list[dict]:
    records, prev = [], GENESIS
    for index in range(length):
        record = make_record(index, prev)
        records.append(record)
        prev = record["chain_digest"]
    return records


def write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    return path


class FrozenDateTime(real_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls.fromisoformat(FROZEN_ISO)


def freeze_clock(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pub.dt, "datetime", FrozenDateTime)


def frozen_publish(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, lane: str | None = None) -> tuple[Path, Path, dict]:
    freeze_clock(monkeypatch)
    log = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    ledger = tmp_path / "ledger.jsonl"
    entry = pub.publish(log, ledger, lane)
    return log, ledger, entry


def digest_and_size(path: Path) -> tuple[int, str]:
    data = path.read_bytes()
    return len(data), hashlib.sha256(data).hexdigest()


def test_input_validation_before_filesystem_touch(tmp_path):
    target = tmp_path / "missing-parent" / "ledger.jsonl"
    for payload in (b"", b"no-newline", b"two\nlines\n", b"middle\nnewline", "text\n"):
        with pytest.raises(ValueError):
            append_bytes_line(target, payload)  # type: ignore[arg-type]
        assert not target.exists() and not target.parent.exists()


def legacy_append_oracle(path: Path, payload: bytes) -> None:
    """Pre-migration write pattern as a proof-of-hole oracle."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(payload.decode("utf-8"))


def test_publication_symlink_victim_refused_before_open(tmp_path, monkeypatch):
    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(b"victim-original\n")
    log = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    ledger = tmp_path / "ledger.jsonl"
    ledger.symlink_to(victim)
    freeze_clock(monkeypatch)
    with pytest.raises(SymlinkTargetRefused):
        pub.publish(log, ledger)
    assert victim.read_bytes() == b"victim-original\n"

    oracle_victim = tmp_path / "oracle-victim.jsonl"
    oracle_victim.write_bytes(b"victim-original\n")
    oracle_link = tmp_path / "oracle-ledger.jsonl"
    oracle_link.symlink_to(oracle_victim)
    legacy_append_oracle(oracle_link, b"oracle-write\n")
    assert oracle_victim.read_bytes() == b"victim-original\noracle-write\n"


def test_byte_identical_victim_behind_symlink_still_refused(tmp_path, monkeypatch):
    reference_dir = tmp_path / "reference"
    reference_dir.mkdir()
    _log, reference_ledger, _entry = frozen_publish(reference_dir, monkeypatch)

    victim = tmp_path / "victim.jsonl"
    victim.write_bytes(reference_ledger.read_bytes())
    log = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    ledger = tmp_path / "ledger.jsonl"
    ledger.symlink_to(victim)
    freeze_clock(monkeypatch)
    with pytest.raises(SymlinkTargetRefused):
        pub.publish(log, ledger)
    assert victim.read_bytes() == reference_ledger.read_bytes()
    assert victim.read_bytes().count(b"\n") == 1

    oracle_victim = tmp_path / "oracle-victim.jsonl"
    oracle_victim.write_bytes(reference_ledger.read_bytes())
    oracle_link = tmp_path / "oracle-ledger.jsonl"
    oracle_link.symlink_to(oracle_victim)
    legacy_append_oracle(oracle_link, reference_ledger.read_bytes())
    assert oracle_victim.read_bytes() == reference_ledger.read_bytes() * 2


def test_fifo_refused_without_hang(tmp_path):
    fifo = tmp_path / "ledger.jsonl"
    os.mkfifo(fifo)
    result: list[object] = []

    def invoke():
        try:
            append_bytes_line(fifo, b'{"x":1}\n')
        except Exception as exc:  # noqa: BLE001 - exact type asserted below
            result.append(exc)

    thread = threading.Thread(target=invoke)
    thread.start()
    thread.join(timeout=1.0)
    assert not thread.is_alive()
    assert result and isinstance(result[0], SymlinkTargetRefused)


def test_parent_symlink_refusal(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)
    with pytest.raises(SymlinkTargetRefused):
        append_bytes_line(link / "ledger.jsonl", b'{"x":1}\n')
    assert not (outside / "ledger.jsonl").exists()


def test_directory_collision_refused(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    ledger.mkdir()
    with pytest.raises(SymlinkTargetRefused):
        append_bytes_line(ledger, b'{"x":1}\n')
    assert ledger.is_dir()


def test_ordinary_absent_ledger_created(tmp_path):
    ledger = tmp_path / "nested" / "ledger.jsonl"
    assert append_bytes_line(ledger, b'{"x":1}\n') == "created"
    assert ledger.read_bytes() == b'{"x":1}\n'


def test_ordinary_existing_ledger_prefix_byte_identical(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    prefix = b'{"old":true}\n'
    ledger.write_bytes(prefix)
    assert append_bytes_line(ledger, b'{"new":false}\n') == "appended"
    assert ledger.read_bytes() == prefix + b'{"new":false}\n'


def test_exact_duplicate_publication_preserved(tmp_path, monkeypatch):
    _log, ledger, _entry = frozen_publish(tmp_path, monkeypatch)
    log = tmp_path / "chain.jsonl"
    pub.publish(log, ledger)
    lines = ledger.read_bytes().splitlines(keepends=True)
    assert len(lines) == 2
    assert lines[0] == lines[1]


def test_mixed_case_lane_and_compact_json_exactness(tmp_path, monkeypatch):
    _log, ledger, entry = frozen_publish(tmp_path, monkeypatch, "MiXeD_Lane")
    expected = json.dumps(entry, separators=(",", ":")) + "\n"
    assert ledger.read_text(encoding="utf-8") == expected
    assert '"lane":"MiXeD_Lane"' in expected
    assert "MiXeD_Lane" in ledger.read_text(encoding="utf-8")


def test_short_write_loop_completes_exact_line(tmp_path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    payload = b'{"short":"write"}\n'
    real_write = os.write
    calls = 0

    def short_write(fd, data):
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_write(fd, data[:5])
        return real_write(fd, data)

    monkeypatch.setattr(os, "write", short_write)
    assert append_bytes_line(ledger, payload) == "created"
    assert calls >= 2
    assert ledger.read_bytes() == payload


def test_write_failure_never_reports_success_and_preserves_prefix(tmp_path, monkeypatch):
    ledger = tmp_path / "ledger.jsonl"
    prefix = b'{"prefix":true}\n'
    ledger.write_bytes(prefix)
    payload = b'{"new":"line"}\n'
    real_write = os.write
    calls = 0

    def failing_write(fd, data):
        nonlocal calls
        calls += 1
        if calls == 1:
            return real_write(fd, data[:4])
        raise OSError("injected write failure")

    monkeypatch.setattr(os, "write", failing_write)
    with pytest.raises(OSError, match="injected write failure"):
        append_bytes_line(ledger, payload)
    data = ledger.read_bytes()
    assert data.startswith(prefix + payload[:4])
    assert data != prefix + payload


def test_cooperating_concurrent_appends_preserve_complete_lines(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    payloads_by_thread = [
        [f'{{"thread":"a","index":{index}}}\n'.encode() for index in range(20)],
        [f'{{"thread":"b","index":{index}}}\n'.encode() for index in range(20)],
    ]
    errors: list[BaseException] = []

    def append(payloads):
        try:
            for payload in payloads:
                append_bytes_line(ledger, payload)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=append, args=(payloads,)) for payloads in payloads_by_thread]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=5.0)
    assert not errors
    assert all(not thread.is_alive() for thread in threads)
    content = ledger.read_bytes()
    expected = {payload for payloads in payloads_by_thread for payload in payloads}
    actual = content.splitlines(keepends=True)
    assert len(actual) == 40
    assert set(actual) == expected
    assert len(set(actual)) == 40


def test_inconsistent_chain_writes_nothing(tmp_path):
    log = tmp_path / "chain.jsonl"
    bad_records = honest_chain()
    bad_records[0]["verdict_digest"] = "0" * 64
    write_jsonl(log, bad_records)
    absent = tmp_path / "absent-ledger.jsonl"
    with pytest.raises(SystemExit, match="refusing to publish"):
        pub.publish(log, absent)
    assert not absent.exists()

    existing = tmp_path / "existing-ledger.jsonl"
    existing.write_bytes(b"unchanged\n")
    with pytest.raises(SystemExit, match="refusing to publish"):
        pub.publish(log, existing)
    assert existing.read_bytes() == b"unchanged\n"


def test_sibling_files_remain_byte_unchanged(tmp_path, monkeypatch):
    sibling = tmp_path / "sibling.bin"
    sibling.write_bytes(b"sibling-original")
    before = sibling.read_bytes()
    frozen_publish(tmp_path, monkeypatch)
    assert sibling.read_bytes() == before


def test_migration_equivalence_ledger_bytes_digest_pins(tmp_path, monkeypatch):
    no_lane_dir = tmp_path / "no-lane"
    no_lane_dir.mkdir()
    _log, no_lane, _entry = frozen_publish(no_lane_dir, monkeypatch)
    assert digest_and_size(no_lane) == NO_LANE_PIN

    mixed_dir = tmp_path / "mixed"
    mixed_dir.mkdir()
    _log, mixed, _entry = frozen_publish(mixed_dir, monkeypatch, "MiXeD_Lane")
    assert digest_and_size(mixed) == MIXED_LANE_PIN

    duplicate_dir = tmp_path / "duplicate"
    duplicate_dir.mkdir()
    log, duplicate, _entry = frozen_publish(duplicate_dir, monkeypatch)
    pub.publish(log, duplicate)
    assert digest_and_size(duplicate) == DUPLICATE_TWO_PIN


def test_success_stdout_shape_unchanged(tmp_path, monkeypatch, capsys):
    log = write_jsonl(tmp_path / "chain.jsonl", honest_chain())
    ledger = tmp_path / "ledger.jsonl"
    freeze_clock(monkeypatch)
    assert pub.main([str(log), str(ledger)]) == 0
    out = capsys.readouterr().out
    assert out.startswith("published head ")
    assert "… (2 records) to " in out
    assert out.endswith(f"{ledger}\n")
