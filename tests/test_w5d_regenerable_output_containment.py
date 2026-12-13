"""W5d1 containment tests: deterministic measurement/replay output writers.

Every test uses fixed report objects or monkeypatched measurement layers —
never live measurement, real verifier execution, network, or LLM. The
migration-equivalence pins were measured by executing both the pre-migration
scripts (extracted via ``git archive origin/main scripts``) and the migrated
scripts with identical fixed inputs in isolated subprocesses; all eleven
surfaces compared byte-identical before the values were pinned here.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import assemble_execution_log_chain as aelc  # noqa: E402
import evidence_containment as ec  # noqa: E402
import measure_defect_directed_mutation as dd  # noqa: E402
import measure_guarddrop_full_cohort as gd  # noqa: E402
import measure_iteration2_copy_tiers as ct  # noqa: E402
import measure_iteration2_semantic_copy as sc  # noqa: E402
import measure_llm_contract_mutation_survival as llm  # noqa: E402
import measure_negative_domain_mutation as nd  # noqa: E402
import measure_replacement_recheck as rr  # noqa: E402
import reconstruct_replay_sidecar as rrs  # noqa: E402
import replay_requires_witness as rw  # noqa: E402
import run_contract_bench as cb  # noqa: E402

# sha256+size pins measured pre/post migration — byte-identical across both
# variants for all eleven surfaces (see module docstring harness description).
# recon-final was intentionally re-pinned by the replay-sidecar hardening:
# its empty-ports fixture is a vacuous closure hazard, now a controlled invalid
# report rather than the pre-hardening compared/rc0 layout.
PINS = {
    "copytiers": (354, "00756c0dcd073cf053d6c5b34908996680514d073bb5ea4a5a94378bb7747d54"),
    "semcopy": (333, "2c06bf694261a4bbde80cb44acf318df85ddda1e3108802092d54a292df25678"),
    "ddmut": (159, "32ced8368aef4137613203ef6c8c9287251cf747e1043fdbde76e38f21ad968a"),
    "guarddrop": (159, "32ced8368aef4137613203ef6c8c9287251cf747e1043fdbde76e38f21ad968a"),
    "llmsurv": (159, "32ced8368aef4137613203ef6c8c9287251cf747e1043fdbde76e38f21ad968a"),
    "negdom": (159, "32ced8368aef4137613203ef6c8c9287251cf747e1043fdbde76e38f21ad968a"),
    "replaywitness": (342, "f0c5ea8d14102b0a872514db2fe79f4108ca516e665fa108e7e0577e0e7facff"),
    "asmchain": (1810, "5761f50d78416bbd60be9998ee7a0732fc7008419f9a87051acf62c14a17a69f"),
    "recon-early": (217, "2e2fa736d6273557365f7312fc6facfd7f511c8adfeeea5c4f4c1408344ce43c"),
    "recon-final": (286, "8614a48273fae5d2acd331f78abfc0827744abe5b66729f9d42b79a673e3fdee"),
    "replcheck": (358, "0dfa68b49be4f593f389343d9142aaea57e92c4f0907123e1f2cff3293bb64ee"),
}

CANDIDATES = [
    {"id": "X", "run": "run1",
     "candidate_ensures": "result.total <= amount and result.total >= 0",
     "baseline_case_ensures": "srclen_free and result.total <= amount and result.total >= 0",
     "reference_ensures": "result.total <= amount and result.total >= 0"},
    {"id": "Y", "run": "run2",
     "candidate_ensures": "srclen <= bufsize implies result.x == srclen",
     "baseline_case_ensures": "srclen_free and result.total <= amount and result.total >= 0",
     "reference_ensures": "result.total <= amount and result.total >= 0"},
]
FIXED_REPORT = {"schema": "mumei-demo.fixed-test/v0", "status": "measured", "rows": [{"id": "fake", "verdict": "x"}], "boundary": "test"}
FIXED_EXECUTOR = Path("/tmp/w5d_driver/fixed-executor")  # fixed nonexistent path string embedded in the report — pin stability depends on the exact literal, never on the path contents


def _wj(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj))


def _make_round(tmp: Path) -> Path:
    rd = tmp / "roundX"
    (rd / "generation" / "prompts" / "X").mkdir(parents=True, exist_ok=True)
    (rd / "generation" / "prompts" / "X" / "run1.txt").write_bytes(b"prompt-bytes")
    _wj(rd / "freeze_handoff.json", {"provenance_class": "test", "manifest_reference": "artifact://candidates/manifest.json", "manifest_digest": "abc", "policy_id": "p"})
    _wj(rd / "generation_evidence.json", {"rows": []})
    _wj(rd / "measurement_manifest.json", {"rows": []})
    return rd


def _fixed_measure(*a, **k):
    return {
        "measurement_integrity": "pass", "problems": [],
        "aggregation": {"cohort": "test", "rows_measured": 1, "false_acceptance_resolution": 1, "baseline_fa_rows": 1,
                        "regression": 0, "baseline_correct_rows": 1, "over_strengthening_indicator": 0, "not_established": 0},
        "rows": [], "pins": {}, "boundary": "test",
    }


def invoke_writer(name: str, tmp: Path, out: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Invoke one writer with fixed input so its deterministic output lands at
    ``out``. Mirrors the migration-equivalence driver exactly."""
    work = tmp / f"work-{name}"
    work.mkdir(parents=True, exist_ok=True)
    if name == "copytiers":
        inp = work / "candidates.json"
        inp.write_text(json.dumps(CANDIDATES))
        monkeypatch.setattr(sys, "argv", ["ct", str(inp), "--output", str(out)])
        ct.main()
    elif name == "semcopy":
        inp = work / "candidates.json"
        inp.write_text(json.dumps(CANDIDATES))
        monkeypatch.setattr(sys, "argv", ["sc", str(inp), "--output", str(out)])
        sc.main()
    elif name in ("ddmut", "guarddrop", "llmsurv", "negdom"):
        module = {"ddmut": dd, "guarddrop": gd, "llmsurv": llm, "negdom": nd}[name]
        monkeypatch.setattr(cb, "load_cases", lambda: ([{"id": "fake"}], []))
        monkeypatch.setattr(module, "build_report", lambda *a, **k: FIXED_REPORT)
        monkeypatch.setattr(sys, "argv", ["x", "--output", str(out)])
        module.main()
    elif name == "replaywitness":
        artifact = {"schema": rw.SCHEMA, "verdict": "not_established", "reason": "fixed-test-artifact", "boundary": rw.BOUNDARY}
        monkeypatch.setattr(rw, "evaluate_replay_witness", lambda *a, **k: dict(artifact))
        cand = work / "candidate.json"
        cand.write_text(json.dumps({"id": "X", "ensures": "true"}))
        rw.main([str(cand), "--mumei-bin", "fake-bin", "--output", str(out)])
    elif name == "asmchain":
        rd = _make_round(work)
        aelc.main(["--round", str(rd), "--out", str(out)])
    elif name == "recon-early":
        round_empty = work / "round-empty"
        round_empty.mkdir(exist_ok=True)
        rrs.close_round(work, round_empty, FIXED_EXECUTOR, out, [], 1)
    elif name == "recon-final":
        round_full = work / "round-full"
        round_full.mkdir(exist_ok=True)
        _wj(round_full / "replay_sidecar_manifest.json", {"binding": {"frozen_plan_digest": "0" * 64}, "executor": {"sha256": "1" * 64}, "ports": {}})
        rrs.close_round(work, round_full, FIXED_EXECUTOR, out, [], 1)
    elif name == "replcheck":
        monkeypatch.setattr(rr, "measure", _fixed_measure)
        monkeypatch.setattr(sys, "argv", ["rr", "--out", str(out)])
        rr.main()
    else:  # pragma: no cover - registry exhaustiveness guard
        raise AssertionError(f"unknown writer {name}")


WRITERS = sorted(PINS)


def legacy_write_oracle(path: Path, payload: bytes) -> None:
    """Pre-migration write pattern as a proof-of-hole oracle."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_dir():
        raise IsADirectoryError(path)
    with open(path, "wb") as handle:  # noqa: PTH123 - intentionally the legacy pattern
        handle.write(payload)


# ---------- byte-exactness and pin regression ----------

@pytest.mark.parametrize("writer", WRITERS)
def test_clean_output_bytes_sha256_size_pins(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    invoke_writer(writer, tmp_path, out, monkeypatch)
    data = out.read_bytes()
    assert (len(data), hashlib.sha256(data).hexdigest()) == PINS[writer]


def test_copytier_file_bytes_no_trailing_newline_stdout_has_one(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out.json"
    invoke_writer("copytiers", tmp_path, out, monkeypatch)
    assert not out.read_bytes().endswith(b"\n")
    assert out.read_bytes().endswith(b"}")
    # stdout path: omit --output — stdout carries exactly one appended newline
    inp = tmp_path / "candidates.json"
    inp.write_text(json.dumps(CANDIDATES))
    monkeypatch.setattr(sys, "argv", ["ct", str(inp)])
    ct.main()
    stdout = capsys.readouterr().out
    assert stdout.endswith("\n") and not stdout.endswith("\n\n")
    assert stdout[:-1] == out.read_bytes().decode("utf-8")
    # semantic copy same trailing-newline asymmetry
    out2 = tmp_path / "out2.json"
    invoke_writer("semcopy", tmp_path, out2, monkeypatch)
    assert not out2.read_bytes().endswith(b"\n")


def test_optional_output_omitted_creates_no_file(tmp_path, monkeypatch, capsys):
    inp = tmp_path / "candidates.json"
    inp.write_text(json.dumps(CANDIDATES))
    monkeypatch.setattr(sys, "argv", ["ct", str(inp)])
    ct.main()
    assert capsys.readouterr().out.endswith("\n")
    assert list(tmp_path.iterdir()) == [inp], "no output file may be created when --output is omitted"
    # mutation family: stdout carries the full report bytes when --output omitted
    monkeypatch.setattr(cb, "load_cases", lambda: ([{"id": "fake"}], []))
    monkeypatch.setattr(dd, "build_report", lambda *a, **k: FIXED_REPORT)
    monkeypatch.setattr(sys, "argv", ["dd"])
    dd.main()
    assert json.loads(capsys.readouterr().out) == FIXED_REPORT
    assert list(tmp_path.iterdir()) == [inp]


# ---------- parametric attack matrix ----------

def test_matrix_registry_complete():
    assert len(WRITERS) == 11
    assert "recon-early" in WRITERS and "recon-final" in WRITERS


@pytest.mark.parametrize("writer", WRITERS)
def test_attack_symlink_victim_refused(writer, tmp_path, monkeypatch):
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-original\n")
    out = tmp_path / "out.json"
    out.symlink_to(victim)
    with pytest.raises((ec.SymlinkTargetRefused, ec.OverwriteConflict)):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    assert victim.read_bytes() == b"victim-original\n"
    # nonvacuity oracle: the pre-migration pattern follows the symlink
    oracle_victim = tmp_path / "oracle-victim.json"
    oracle_victim.write_bytes(b"victim-original\n")
    oracle_link = tmp_path / "oracle-out.json"
    oracle_link.symlink_to(oracle_victim)
    legacy_write_oracle(oracle_link, b"payload\n")
    assert oracle_victim.read_bytes() == b"payload\n"


@pytest.mark.parametrize("writer", WRITERS)
def test_attack_byte_identical_symlink_victim_still_refused(writer, tmp_path, monkeypatch):
    reference = tmp_path / "reference"
    reference.mkdir()
    ref_out = reference / "out.json"
    invoke_writer(writer, reference, ref_out, monkeypatch)
    intended = ref_out.read_bytes()
    victim = tmp_path / "victim.json"
    victim.write_bytes(intended)
    victim_before = victim.stat()
    out = tmp_path / "out.json"
    out.symlink_to(victim)
    with pytest.raises((ec.SymlinkTargetRefused, ec.OverwriteConflict)):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    victim_after = victim.stat()
    assert victim.read_bytes() == intended
    # migrated side: the victim is never rewritten — nanosecond timestamps
    # must be exactly unchanged, not merely the byte content
    assert (victim_after.st_mtime_ns, victim_after.st_ctime_ns) == (victim_before.st_mtime_ns, victim_before.st_ctime_ns)
    # nonvacuity oracle: the legacy pattern silently follows even a
    # byte-identical symlink and performs a real in-place truncate+rewrite.
    # Content equality cannot witness that rewrite, so witness it by the
    # mtime/ctime change instead. The small sleep keeps this deterministic on
    # CI Linux: ext4 timestamps are nanosecond-resolution, so 20ms is far
    # beyond any granularity boundary while adding only ~0.2s across the
    # 11-writer parametric matrix.
    oracle_victim = tmp_path / "oracle-victim.json"
    oracle_victim.write_bytes(intended)
    oracle_link = tmp_path / "oracle-out.json"
    oracle_link.symlink_to(oracle_victim)
    oracle_before = oracle_victim.stat()
    time.sleep(0.02)
    legacy_write_oracle(oracle_link, intended)
    oracle_after = oracle_victim.stat()
    assert oracle_victim.read_bytes() == intended  # same bytes — yet redirection really happened:
    assert (oracle_after.st_mtime_ns, oracle_after.st_ctime_ns) != (oracle_before.st_mtime_ns, oracle_before.st_ctime_ns)


@pytest.mark.parametrize("writer", WRITERS)
def test_attack_fifo_no_hang(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    os.mkfifo(out)
    errors: list[BaseException] = []

    def invoke():
        try:
            invoke_writer(writer, tmp_path, out, monkeypatch)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    # monkeypatch is not thread-safe for sys.argv mutation writers; run fifo
    # refusal in-thread — the refusal must happen before any open, so no hang
    thread = threading.Thread(target=invoke, daemon=True)
    thread.start()
    thread.join(timeout=10.0)
    assert not thread.is_alive(), f"{writer}: invocation hung on FIFO"
    assert errors, f"{writer}: FIFO was not refused"


@pytest.mark.parametrize("writer", WRITERS)
def test_attack_parent_symlink_refused(writer, tmp_path, monkeypatch):
    outside = tmp_path / "outside"
    outside.mkdir()
    link = tmp_path / "link"
    link.symlink_to(outside, target_is_directory=True)
    out = link / "out.json"
    with pytest.raises((ec.SymlinkTargetRefused, ec.OverwriteConflict)):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    assert not (outside / "out.json").exists()


@pytest.mark.parametrize("writer", WRITERS)
def test_attack_directory_collision_refused(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    out.mkdir()
    with pytest.raises((ec.SymlinkTargetRefused, ec.OverwriteConflict, IsADirectoryError, OSError)):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    assert out.is_dir() and not list(out.iterdir())


@pytest.mark.parametrize("writer", WRITERS)
def test_identical_regular_regeneration_accepted(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    invoke_writer(writer, tmp_path, out, monkeypatch)
    data = out.read_bytes()
    # second identical regeneration succeeds as a no-op — legitimate reruns work
    invoke_writer(writer, tmp_path, out, monkeypatch)
    assert out.read_bytes() == data


@pytest.mark.parametrize("writer", WRITERS)
def test_conflicting_regular_bytes_fail_closed(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    out.write_bytes(b"conflicting-prior-evidence\n")
    with pytest.raises(ec.OverwriteConflict):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    assert out.read_bytes() == b"conflicting-prior-evidence\n"
    # nonvacuity oracle: pre-migration silently superseded measurement evidence
    oracle = tmp_path / "oracle.json"
    oracle.write_bytes(b"conflicting-prior-evidence\n")
    legacy_write_oracle(oracle, b"new-evidence\n")
    assert oracle.read_bytes() == b"new-evidence\n"


class _PrefixThenFail:
    """File-like object that writes a partial prefix to the real fd, then
    fails mid-write — a genuine partial-write fault, not a zero-byte refusal."""

    def __init__(self, fd):
        self._fd = fd

    def write(self, data):
        os.write(self._fd, bytes(data[:4]))
        raise OSError("injected write failure")

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        os.close(self._fd)
        return False


@pytest.mark.parametrize("writer", WRITERS)
def test_fault_injection_no_partial_target(writer, tmp_path, monkeypatch):
    out = tmp_path / "out.json"
    real_fdopen = os.fdopen

    def failing_fdopen(fd, mode="r", *args, **kwargs):
        if mode == "wb":
            return _PrefixThenFail(fd)
        return real_fdopen(fd, mode, *args, **kwargs)

    monkeypatch.setattr(os, "fdopen", failing_fdopen)
    with pytest.raises(OSError, match="injected write failure"):
        invoke_writer(writer, tmp_path, out, monkeypatch)
    assert not out.exists(), f"{writer}: partial bytes visible at target after write failure"
    # nonvacuity oracle: the pre-migration direct-write pattern leaves
    # truncated partial bytes visible at the target on the same fault
    oracle = tmp_path / "oracle.json"
    fd_oracle = os.open(oracle, os.O_WRONLY | os.O_CREAT, 0o644)
    failing = _PrefixThenFail(fd_oracle)
    with pytest.raises(OSError):
        failing.write(b'{"partial": true}')
    os.close(fd_oracle)
    assert oracle.exists() and len(oracle.read_bytes()) == 4


@pytest.mark.parametrize("writer", WRITERS)
def test_sibling_isolation(writer, tmp_path, monkeypatch):
    sibling = tmp_path / "sibling.bin"
    sibling.write_bytes(b"sibling-original")
    out = tmp_path / "out.json"
    invoke_writer(writer, tmp_path, out, monkeypatch)
    assert sibling.read_bytes() == b"sibling-original"


# ---------- writer-specific regression proofs ----------

def test_reconstruct_early_path_attack_explicit(tmp_path):
    """The early absent-manifest write is itself contained — fixing only the
    final write would leave this path exploitable."""
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-original\n")
    report_out = tmp_path / "report.json"
    report_out.symlink_to(victim)
    round_empty = tmp_path / "round-empty"
    round_empty.mkdir()
    with pytest.raises((ec.SymlinkTargetRefused, ec.OverwriteConflict)):
        rrs.close_round(tmp_path, round_empty, FIXED_EXECUTOR, report_out, [], 1)
    assert victim.read_bytes() == b"victim-original\n"


def test_reconstruct_both_write_sites_shared_and_byte_distinct(tmp_path, monkeypatch):
    """Early and final reports are different bytes through the one shared write
    call — the pin digests differ and both match the pinned values."""
    early = tmp_path / "early.json"
    invoke_writer("recon-early", tmp_path, early, monkeypatch)
    final = tmp_path / "final.json"
    invoke_writer("recon-final", tmp_path, final, monkeypatch)
    assert early.read_bytes() != final.read_bytes()
    assert not early.read_bytes().endswith(b"\n") and not final.read_bytes().endswith(b"\n")


def test_conflicting_output_reports_drift_not_overwrite(tmp_path, monkeypatch):
    """A differing rerun is measurement drift: the writer never silently
    supersedes prior evidence even for operator-selected outputs."""
    out = tmp_path / "out.json"
    invoke_writer("ddmut", tmp_path, out, monkeypatch)
    original = out.read_bytes()
    monkeypatch.setattr(dd, "build_report", lambda *a, **k: {**FIXED_REPORT, "status": "drifted"})
    monkeypatch.setattr(sys, "argv", ["dd", "--output", str(out)])
    with pytest.raises(ec.OverwriteConflict):
        dd.main()
    assert out.read_bytes() == original


def test_optional_output_stdout_unchanged_replay_witness(tmp_path, monkeypatch, capsys):
    artifact = {"schema": rw.SCHEMA, "verdict": "not_established", "reason": "fixed-test-artifact", "boundary": rw.BOUNDARY}
    monkeypatch.setattr(rw, "evaluate_replay_witness", lambda *a, **k: dict(artifact))
    cand = tmp_path / "candidate.json"
    cand.write_text(json.dumps({"id": "X"}))
    rw.main([str(cand), "--mumei-bin", "fake-bin"])
    out = capsys.readouterr().out
    assert json.loads(out)["verdict"] == "not_established"
    assert list(tmp_path.iterdir()) == [cand]
