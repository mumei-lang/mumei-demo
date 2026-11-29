"""Offline tests for the execution-chain value measurement script."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import measure_execution_chain_value as mv  # noqa: E402


def test_detected_flags_inconsistent_chain():
    records = [
        {"schema": "mumei.execution-log-entry/v1", "prev_chain_digest": "genesis",
         "input_digest": "a" * 64, "verdict_digest": "b" * 64, "verifier_build": "x", "declared_at": "t"},
        {"schema": "mumei.execution-log-entry/v1", "prev_chain_digest": "wrong",
         "input_digest": "a" * 64, "verdict_digest": "b" * 64, "verifier_build": "x", "declared_at": "t"},
    ]
    assert mv.detected(records)


def test_probe_source_is_a_valid_atom_shape():
    assert mv.PROBE.count("atom ") == 1
    assert "ensures:" in mv.PROBE and "body:" in mv.PROBE


def test_measure_requires_mumei_bin_env(monkeypatch, capsys):
    monkeypatch.delenv("MUMEI_BIN", raising=False)
    assert mv.main() == 2
