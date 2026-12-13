"""Tests for scripts/reconstruct_replay_sidecar.py.

Unit-level tests use synthetic fixtures; no executor or network needed.
Evidence scope: machinery behavior only.
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import reconstruct_replay_sidecar as rrs
import validate_iteration2_v2_schemas as v2schemas


def write(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


def make_repo(tmp: Path, buggy: bytes = b"buggy-content", fixed: bytes = b"fixed-content") -> Path:
    port_dir = tmp / "proofs/py/py-01-x/TS01-D01"
    write(port_dir / "buggy.mm", buggy)
    write(port_dir / "fixed.mm", fixed)
    return tmp


def make_manifest(tmp: Path, buggy: bytes = b"buggy-content", fixed: bytes = b"fixed-content") -> dict:
    return {
        "binding": {"frozen_plan_digest": "abc"},
        "executor": {"sha256": "0" * 64},
        "ports": {
            "TS01-D01/run1": {
                "port_path_in_producer_repo": "proofs/py/py-01-x/TS01-D01",
                "buggy_mm_sha256": hashlib.sha256(buggy).hexdigest(),
                "fixed_mm_sha256": hashlib.sha256(fixed).hexdigest(),
            }
        },
    }


def test_verify_z3_runtime_verified(tmp_path):
    lib = tmp_path / "libz3.so"
    payload = b"fake-z3"
    write(lib, payload)
    digest = hashlib.sha256(payload).hexdigest()
    orig = rrs.Z3_LIB_SHA256
    rrs.Z3_LIB_SHA256 = digest
    try:
        res = rrs.verify_z3_runtime(lib)
    finally:
        rrs.Z3_LIB_SHA256 = orig
    assert res["status"] == "verified"
    assert res["actual_sha256"] == digest


def test_verify_z3_runtime_missing(tmp_path):
    res = rrs.verify_z3_runtime(tmp_path / "absent.so")
    assert res["status"] == "not_established"


def test_verify_z3_runtime_diverged(tmp_path):
    lib = tmp_path / "libz3.so"
    write(lib, b"wrong-bytes")
    res = rrs.verify_z3_runtime(lib)
    assert res["status"] == "diverged"


def test_verify_ports_all_match(tmp_path):
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path)
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 1
    assert res["summary"]["diverged_or_missing_rows"] == 0


def test_verify_ports_diverged_bytes_fail_closed(tmp_path):
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path, buggy=b"different-content")
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 0
    assert res["rows"]["TS01-D01/run1"]["checks"]["buggy.mm"]["status"] == "diverged"


def test_verify_ports_missing_file(tmp_path):
    repo = tmp_path
    manifest = make_manifest(tmp_path)
    res = rrs.verify_ports(repo, manifest)
    assert res["summary"]["verified_rows"] == 0
    assert res["rows"]["TS01-D01/run1"]["checks"]["buggy.mm"]["status"] == "missing"


def test_verdict_mapping():
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "success"}) == "proven"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "failed"}) == "refuted"
    assert rrs.verdict_from_replay({"status": "executed", "verify_status": "other"}) == "not_established"
    assert rrs.verdict_from_replay({"status": "not_established"}) == "not_established"


def test_executor_empty_stdout_is_empty_object_not_malformed_boundary(tmp_path):
    executor = write_executable(tmp_path / "empty-executor", "#!/usr/bin/env python3\n")
    mm = tmp_path / "case-input.mm"
    mm.write_bytes(b"input")
    replay = rrs.replay_row(executor, mm, 5)
    assert replay["status"] == "executed"
    assert replay["exit_code"] == 0
    assert replay["verify_status"] is None
    assert rrs.verdict_from_replay(replay) == "not_established"


def test_executor_nonzero_exit_and_stderr_do_not_override_success_json_boundary(tmp_path):
    executor = write_executable(
        tmp_path / "nonzero-executor",
        "#!/usr/bin/env python3\nimport json,sys\nsys.stderr.write('diagnostic')\nprint(json.dumps({'status':'success'}))\nsys.exit(3)\n",
    )
    mm = tmp_path / "case-input.mm"
    mm.write_bytes(b"input")
    replay = rrs.replay_row(executor, mm, 5)
    assert replay["status"] == "executed"
    assert replay["exit_code"] == 3
    assert replay["verify_status"] == "success"
    assert "stderr" not in replay
    assert rrs.verdict_from_replay(replay) == "proven"


def test_close_round_missing_manifest_fail_closed(tmp_path):
    out = tmp_path / "report.json"
    rc = rrs.close_round(tmp_path, tmp_path / "evidence/iteration2/roundX", tmp_path / "no-exec", out, [], 5)
    assert rc == 1
    report = json.loads(out.read_text())
    assert report["status"] == "not_established"
    assert list(report.keys()) == ["round", "schema", "boundary", "status", "reason"]


def test_close_round_port_verification_without_executor(tmp_path):
    """Without an executor binary, port verification still runs and replay rows stay absent."""
    repo = make_repo(tmp_path)
    manifest = make_manifest(tmp_path)
    round_dir = tmp_path / "evidence/iteration2/roundT"
    round_dir.mkdir(parents=True)
    (round_dir / "replay_sidecar_manifest.json").write_text(json.dumps(manifest))
    out = tmp_path / "report.json"
    rc = rrs.close_round(tmp_path, round_dir, tmp_path / "no-exec", out, [], 5)
    report = json.loads(out.read_text())
    assert report["ports"]["summary"]["verified_rows"] == 1
    assert report["replay_rows"] == {}
    assert report["executor"]["byte_identity"] == "rebuilt_non_identical"
    # hardening: no replayed rows is incomplete evidence, never vacuous success
    assert rc == 1
    assert report["closure_status"] == "not_established"


@pytest.mark.parametrize("variant,expected", [("buggy", "refuted"), ("fixed", "proven")])
def test_row_expected_outcome_extraction_shape(variant, expected):
    row = {
        "baseline_label_reference": {
            "artifact_row_reference": "rows[id=TS01-D01,run=1]",
            "buggy_outcome": "refuted",
            "fixed_outcome": "proven",
        }
    }
    ref = row["baseline_label_reference"]["artifact_row_reference"]
    row_id = rrs.parse_artifact_row_reference(ref)
    assert row_id == "TS01-D01/run1"
    assert row["baseline_label_reference"][f"{variant}_outcome"] == expected


# ---------- fail-closed hardening regression tests ----------

FIXED_VALID_EXECUTOR = Path("/tmp/mumei-demo-replay-sidecar-test-executor")
VALID_BASELINE_PIN = (2852, "93b52341ed332701241e635f9703ee1ca7a70d56866e81d861f106a636ad2717")
EXECUTOR_SOURCE = (
    "#!/usr/bin/env python3\n"
    "import json,sys,pathlib\n"
    "content=pathlib.Path(sys.argv[-1]).read_text()\n"
    "print(json.dumps({\"status\":\"failed\" if \"buggy\" in content else \"success\"}))\n"
)
PARTIAL_EXECUTOR_SOURCE = (
    "#!/usr/bin/env python3\n"
    "import json,sys,time,pathlib\n"
    "content=pathlib.Path(sys.argv[-1]).read_text()\n"
    "if 'sleep' in content: time.sleep(3)\n"
    "print(json.dumps({\"status\":\"failed\" if \"buggy\" in content else \"success\"}))\n"
)
BUGGY_TIMEOUT_EXECUTOR_SOURCE = (
    "#!/usr/bin/env python3\n"
    "import json,sys,time,pathlib\n"
    "content=pathlib.Path(sys.argv[-1]).read_text()\n"
    "if 'buggy' in content: time.sleep(3)\n"
    "print(json.dumps({\"status\":\"success\"}))\n"
)
BUGGY_TIMEOUT_FIXED_MISMATCH_EXECUTOR_SOURCE = (
    "#!/usr/bin/env python3\n"
    "import json,sys,time,pathlib\n"
    "content=pathlib.Path(sys.argv[-1]).read_text()\n"
    "if 'buggy' in content: time.sleep(3)\n"
    "print(json.dumps({\"status\":\"failed\"}))\n"
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_executable(path: Path, source: str) -> Path:
    path.write_text(source)
    path.chmod(0o755)
    return path


def make_hardening_case(tmp_path: Path, *, rows=("X",), sleep_rows=(), diverge_fixed=False, write_recorded=True):
    root = tmp_path
    round_dir = root / "evidence/iteration2/roundX"
    round_dir.mkdir(parents=True)
    ports = {}
    recorded_rows = []
    for row in rows:
        port_dir = root / "ports" / row
        port_dir.mkdir(parents=True)
        suffix = b"-sleep" if row in sleep_rows else b""
        buggy = b"buggy" + suffix
        fixed = b"fixed" + suffix
        write(port_dir / "buggy.mm", buggy)
        write(port_dir / "fixed.mm", fixed)
        ports[f"{row}/run1"] = {
            "port_path_in_producer_repo": f"ports/{row}",
            "buggy_mm_sha256": sha256_bytes(buggy),
            "fixed_mm_sha256": sha256_bytes(fixed),
        }
        recorded_rows.append({
            "baseline_label_reference": {
                "artifact_row_reference": f"rows[id={row},run=1]",
                "buggy_outcome": "refuted",
                "fixed_outcome": "refuted" if diverge_fixed else "proven",
            }
        })
    manifest = {
        "binding": {"frozen_plan_digest": "0" * 64},
        "executor": {"sha256": "1" * 64},
        "ports": ports,
    }
    (round_dir / "replay_sidecar_manifest.json").write_text(json.dumps(manifest))
    if write_recorded:
        (round_dir / "report.training.json").write_text(json.dumps({"rows": recorded_rows}))
    return root, round_dir, root / "report.json"


def strict_report(path: Path):
    return rrs.strict_json_loads_bytes(path.read_bytes(), "test report")


def strict_stdout(capsys):
    captured = capsys.readouterr()
    assert captured.err == ""
    assert captured.out
    return rrs.strict_json_loads_bytes(captured.out.encode("utf-8"), "stdout")


def test_valid_replay_baseline_output_bytes_unchanged(tmp_path, capsys):
    write_executable(FIXED_VALID_EXECUTOR, EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, FIXED_VALID_EXECUTOR, out, [], 5)
    stdout = strict_stdout(capsys)
    data = out.read_bytes()
    assert rc == 0
    assert stdout["closure_status"] == "compared"
    assert (len(data), hashlib.sha256(data).hexdigest()) == VALID_BASELINE_PIN
    parsed = strict_report(out)
    assert parsed["closure_status"] == "compared"
    assert parsed["replay_summary"] == {"reproduced": 1, "diverged": 0, "not_established": 0}
    assert sum(parsed["replay_summary"].values()) == parsed["replay_coverage"]["rows_replayed"] == len(parsed["replay_rows"]) == 1


def test_executor_missing_is_not_vacuously_compared(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 5)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["closure_status"] == "not_established"
    assert report["closure_status"] == "not_established"
    assert report["replay_coverage"]["rows_replayed"] == 0
    assert report["replay_coverage"]["port_rows_without_recorded_report_row"] == ["X/run1"]


def test_executor_timeout_is_not_established_not_compared(tmp_path, capsys):
    sleeper = write_executable(tmp_path / "sleep-executor", "#!/usr/bin/env python3\nimport time\ntime.sleep(3)\n")
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, sleeper, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["closure_status"] == "not_established"
    assert report["replay_summary"] == {"reproduced": 0, "diverged": 0, "not_established": 1}
    assert report["replay_rows"]["X/run1"]["status"] == "not_established"


def test_partial_replay_distinguishes_compared_and_not_established_rows(tmp_path, capsys):
    executor = write_executable(tmp_path / "partial-executor", PARTIAL_EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path, rows=("X", "Y"), sleep_rows=("Y",))
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["closure_status"] == "not_established"
    assert report["replay_summary"] == {"reproduced": 1, "diverged": 0, "not_established": 1}
    assert report["replay_rows"]["X/run1"]["status"] == "reproduced"
    assert report["replay_rows"]["Y/run1"]["status"] == "not_established"
    assert report["replay_coverage"]["rows_replayed"] == 2


def test_mixed_timeout_and_executed_match_is_not_established_not_diverged(tmp_path, capsys):
    executor = write_executable(tmp_path / "buggy-timeout-executor", BUGGY_TIMEOUT_EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    row = report["replay_rows"]["X/run1"]
    assert row["variants"]["buggy"]["replay"] == "not_established"
    assert row["variants"]["buggy"]["verdict"] == "not_established"
    assert row["variants"]["fixed"]["replay"] == "executed"
    assert row["variants"]["fixed"]["verdict"] == "proven"
    assert row["variants"]["fixed"]["match"] is True
    assert row["status"] == "not_established"
    assert report["replay_summary"] == {"reproduced": 0, "diverged": 0, "not_established": 1}
    assert report["closure_status"] == "not_established"
    assert sum(report["replay_summary"].values()) == report["replay_coverage"]["rows_replayed"] == len(report["replay_rows"]) == 1


def test_mixed_timeout_and_executed_mismatch_remains_diverged(tmp_path, capsys):
    executor = write_executable(tmp_path / "buggy-timeout-fixed-mismatch-executor", BUGGY_TIMEOUT_FIXED_MISMATCH_EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    row = report["replay_rows"]["X/run1"]
    assert row["variants"]["buggy"]["replay"] == "not_established"
    assert row["variants"]["fixed"]["replay"] == "executed"
    assert row["variants"]["fixed"]["verdict"] == "refuted"
    assert row["variants"]["fixed"]["expected"] == "proven"
    assert row["variants"]["fixed"]["match"] is False
    assert row["status"] == "diverged"
    assert report["replay_summary"] == {"reproduced": 0, "diverged": 1, "not_established": 0}
    assert report["closure_status"] == "fail_closed"
    assert sum(report["replay_summary"].values()) == report["replay_coverage"]["rows_replayed"] == len(report["replay_rows"]) == 1


def test_verdict_divergence_remains_fail_closed_nonvacuity_control(tmp_path, capsys):
    write_executable(FIXED_VALID_EXECUTOR, EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path, diverge_fixed=True)
    rc = rrs.close_round(root, round_dir, FIXED_VALID_EXECUTOR, out, [], 5)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["closure_status"] == "fail_closed"
    assert report["replay_summary"]["diverged"] == 1
    assert report["replay_rows"]["X/run1"]["status"] == "diverged"


def test_report_write_once_identical_and_differing_conflict_boundary(tmp_path, capsys):
    executor = write_executable(tmp_path / "valid-executor", EXECUTOR_SOURCE)

    root, round_dir, out = make_hardening_case(tmp_path / "identical-case")
    rc = rrs.close_round(root, round_dir, executor, out, [], 5)
    first = out.read_bytes()
    capsys.readouterr()
    rc2 = rrs.close_round(root, round_dir, executor, out, [], 5)
    second = out.read_bytes()
    capsys.readouterr()
    assert (rc, rc2) == (0, 0)
    assert first == second

    root2, round_dir2, out2 = make_hardening_case(tmp_path / "conflict-case")
    out2.write_bytes(b"differing-preexisting-report")
    with pytest.raises(rrs.ec.OverwriteConflict):
        rrs.close_round(root2, round_dir2, executor, out2, [], 5)
    assert out2.read_bytes() == b"differing-preexisting-report"


def test_round_outside_repo_controlled_invalid_stdout_without_report_write(tmp_path, capsys):
    root = tmp_path / "repo"
    root.mkdir()
    outside_round = tmp_path / "outside-round"
    outside_round.mkdir()
    out = tmp_path / "report.json"
    rc = rrs.close_round(root, outside_round, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert stdout["problems"] == ["round directory escapes the repository root"]
    assert not out.exists()


def test_write_target_preflight_precedes_round_root_validation(tmp_path, capsys):
    root = tmp_path / "repo"
    root.mkdir()
    outside_round = tmp_path / "outside-round"
    outside_round.mkdir()
    target = outside_round / "embedded-report.json"
    rc = rrs.close_round(root, outside_round, tmp_path / "missing-executor", target, [], 1)
    stdout = strict_stdout(capsys)
    assert rc == 2
    assert stdout["status"] == "write_refused"
    assert stdout["problems"] == ["report target is inside the round evidence directory"]
    assert not target.exists()


@pytest.mark.parametrize("target_kind", ["inside-round", "inside-evidence"])
def test_report_inside_round_or_evidence_tree_rejected_before_write(tmp_path, capsys, target_kind):
    root, round_dir, _out = make_hardening_case(tmp_path)
    target = round_dir / "embedded.json" if target_kind == "inside-round" else root / "evidence" / "other.json"
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", target, [], 1)
    stdout = strict_stdout(capsys)
    assert rc == 2
    assert stdout["status"] == "write_refused"
    assert not target.exists()


@pytest.mark.parametrize("raw,expected", [
    (b"{", "malformed JSON"),
    (b'{"binding":{},"binding":{},"executor":{},"ports":{}}', "duplicate object key"),
    (b'{"binding":{"frozen_plan_digest":NaN},"executor":{},"ports":{}}', "non-finite JSON constant"),
    (b'{"binding":{"frozen_plan_digest":Infinity},"executor":{},"ports":{}}', "non-finite JSON constant"),
    (b'{"binding":{"frozen_plan_digest":1e999},"executor":{},"ports":{}}', "overflows to non-finite"),
    (b'{"binding":{"frozen_plan_digest":-1e999},"executor":{},"ports":{}}', "overflows to non-finite"),
    (b'\xff', "invalid UTF-8"),
])
def test_manifest_strict_json_fail_closed_controlled_report(tmp_path, capsys, raw, expected):
    root, round_dir, out = make_hardening_case(tmp_path)
    (round_dir / "replay_sidecar_manifest.json").write_bytes(raw)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert list(stdout.keys()) == ["schema", "boundary", "round", "status", "problems", "closure_status"]
    assert report["status"] == "invalid"
    assert list(report.keys()) == ["round", "schema", "boundary", "status", "problems", "closure_status"]
    assert any(expected in problem for problem in report["problems"])


def test_strict_json_finite_float_still_accepted():
    assert rrs.strict_json_loads_bytes(b'{"x":1e308}', "finite")["x"] == 1e308


@pytest.mark.parametrize("mutation,expected", [
    (lambda m: m.pop("ports"), "manifest.ports is missing"),
    (lambda m: m.__setitem__("ports", []), "manifest.ports is not an object"),
    (lambda m: m.__setitem__("ports", {}), "vacuous replay closure"),
    (lambda m: m["binding"].__setitem__("frozen_plan_digest", 42), "frozen_plan_digest is not a string"),
    (lambda m: m["executor"].__setitem__("sha256", []), "executor.sha256 is not a string"),
    (lambda m: m["ports"]["X/run1"].__setitem__("port_path_in_producer_repo", "../ports/X"), "strict contained relative path"),
    (lambda m: m["ports"]["X/run1"].__setitem__("port_path_in_producer_repo", "/tmp/ports/X"), "strict contained relative path"),
    (lambda m: m["ports"]["X/run1"].__setitem__("buggy_mm_sha256", True), "lowercase hex sha256"),
])
def test_manifest_shape_type_and_traversal_controlled_invalid(tmp_path, capsys, mutation, expected):
    root, round_dir, out = make_hardening_case(tmp_path)
    manifest = json.loads((round_dir / "replay_sidecar_manifest.json").read_text())
    mutation(manifest)
    (round_dir / "replay_sidecar_manifest.json").write_text(json.dumps(manifest))
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["status"] == "invalid"
    assert any(expected in problem for problem in report["problems"])


def test_manifest_symlink_rejected_before_any_input_byte_read(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    manifest = round_dir / "replay_sidecar_manifest.json"
    victim = tmp_path / "byte-identical-manifest-victim.json"
    victim.write_bytes(manifest.read_bytes())
    before = victim.stat()
    manifest.unlink()
    manifest.symlink_to(victim)
    read_calls = []
    original_read_bytes = Path.read_bytes

    def traced_read_bytes(self):
        read_calls.append(str(self))
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", traced_read_bytes)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    monkeypatch.undo()
    strict_stdout(capsys)
    report = strict_report(out)
    after = victim.stat()
    assert rc == 1
    assert report["status"] == "invalid"
    assert any("symlink" in problem for problem in report["problems"])
    assert read_calls == []
    assert (after.st_mtime_ns, after.st_ctime_ns) == (before.st_mtime_ns, before.st_ctime_ns)


def test_port_parent_symlink_rejected_before_port_byte_read(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    real_ports = tmp_path / "ports-real"
    (tmp_path / "ports").rename(real_ports)
    (tmp_path / "ports").symlink_to(real_ports, target_is_directory=True)
    read_calls = []
    original_read_bytes = Path.read_bytes

    def traced_read_bytes(self):
        read_calls.append(str(self))
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", traced_read_bytes)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    monkeypatch.undo()
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["closure_status"] == "fail_closed"
    check = report["ports"]["rows"]["X/run1"]["checks"]["buggy.mm"]
    assert check["status"] == "invalid"
    assert "symlink" in check["problem"]
    assert not any(path.endswith(("buggy.mm", "fixed.mm")) for path in read_calls)


def test_port_nonregular_fifo_rejected_without_read_or_hang(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    fifo = tmp_path / "ports/X/buggy.mm"
    fifo.unlink()
    os.mkfifo(fifo)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["ports"]["rows"]["X/run1"]["checks"]["buggy.mm"]["status"] == "invalid"
    assert report["closure_status"] == "fail_closed"


def test_executor_symlink_byte_identical_victim_rejected_before_hash_or_execute(tmp_path, capsys, monkeypatch):
    write_executable(FIXED_VALID_EXECUTOR, EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    victim = tmp_path / "executor-victim"
    victim.write_bytes(FIXED_VALID_EXECUTOR.read_bytes())
    victim.chmod(0o755)
    link = tmp_path / "executor-link"
    link.symlink_to(victim)
    read_calls = []
    original_read_bytes = Path.read_bytes

    def traced_read_bytes(self):
        read_calls.append(str(self))
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", traced_read_bytes)
    rc = rrs.close_round(root, round_dir, link, out, [], 1)
    monkeypatch.undo()
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["status"] == "invalid"
    assert not any(str(victim) == path or str(link) == path for path in read_calls)


def test_z3_symlink_rejected_before_digest_read(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    z3 = tmp_path / "z3-runtime/lib"
    z3.mkdir(parents=True)
    victim = tmp_path / "z3-victim"
    victim.write_bytes(b"not official z3")
    (z3 / "libz3.so").symlink_to(victim)
    read_calls = []
    original_read_bytes = Path.read_bytes

    def traced_read_bytes(self):
        read_calls.append(str(self))
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", traced_read_bytes)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    monkeypatch.undo()
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["z3_runtime"]["status"] == "invalid"
    assert str(z3 / "libz3.so") not in read_calls
    assert str(victim) not in read_calls


def test_recorded_report_malformed_or_type_mismatch_controlled_invalid(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    (round_dir / "report.training.json").write_text("{")
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["status"] == "invalid"
    assert any("recorded report" in problem for problem in report["problems"])


def test_cli_output_symlink_write_refusal_is_strict_json_without_traceback(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    victim = tmp_path / "victim.json"
    victim.write_bytes(b"victim-original")
    out.symlink_to(victim)
    argv = [
        "--repo", str(root),
        "--round", "evidence/iteration2/roundX",
        "--executor", str(tmp_path / "missing-executor"),
        "--report", str(out),
    ]
    rc = rrs.main(argv)
    stdout = strict_stdout(capsys)
    assert rc == 2
    assert stdout["status"] == "write_refused"
    assert victim.read_bytes() == b"victim-original"


def test_port_nonregular_parent_component_rejected(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    blocker = tmp_path / "ports/X-as-file"
    blocker.write_bytes(b"not a directory")
    manifest = json.loads((round_dir / "replay_sidecar_manifest.json").read_text())
    manifest["ports"]["X/run1"]["port_path_in_producer_repo"] = "ports/X-as-file/child"
    (round_dir / "replay_sidecar_manifest.json").write_text(json.dumps(manifest))
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert report["ports"]["rows"]["X/run1"]["checks"]["buggy.mm"]["status"] == "invalid"
    assert "non-directory parent" in report["ports"]["rows"]["X/run1"]["checks"]["buggy.mm"]["problem"]


def test_cli_malformed_manifest_controlled_invalid_no_traceback(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    (round_dir / "replay_sidecar_manifest.json").write_text("{")
    rc = rrs.main([
        "--repo", str(root),
        "--round", "evidence/iteration2/roundX",
        "--executor", str(tmp_path / "missing-executor"),
        "--report", str(out),
    ])
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"


# ---------- post-#887 executor-output and read-error hardening ----------

def write_payload_executor(path: Path, payload: str) -> Path:
    path.write_text("#!/usr/bin/env python3\nimport sys\nsys.stdout.write(%r)\n" % payload)
    path.chmod(0o755)
    return path


def force_unreadable(path: Path, monkeypatch):
    """Make a path unreadable, using a targeted read fault when chmod is insufficient."""
    path.chmod(0)
    try:
        path.read_bytes()
    except PermissionError:
        return
    original_read_bytes = Path.read_bytes

    def guarded_read_bytes(self):
        if self == path:
            raise PermissionError(13, "Permission denied", os.fspath(self))
        return original_read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", guarded_read_bytes)


@pytest.mark.parametrize("payload", ["[]", "null", '"text"', "42", "true"])
def test_executor_output_json_nonobject_is_row_not_established(tmp_path, capsys, payload):
    executor = write_payload_executor(tmp_path / "executor", payload)
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["closure_status"] == "not_established"
    assert report["closure_status"] == "not_established"
    assert report["replay_rows"]["X/run1"]["status"] == "not_established"
    assert report["replay_summary"] == {"reproduced": 0, "diverged": 0, "not_established": 1}
    assert report["replay_rows"]["X/run1"]["variants"]["buggy"]["replay"] == "not_established"
    row_replay = rrs.replay_row(executor, tmp_path / "ports/X/buggy.mm", 1)
    assert row_replay["status"] == "not_established"
    assert "top-level is not an object" in row_replay["reason"]


@pytest.mark.parametrize("payload,expected", [
    ('{"status":"success","status":"failed"}', "duplicate object key"),
    ('{"status":"success","x":NaN}', "non-finite JSON constant"),
    ('{"status":"success","x":Infinity}', "non-finite JSON constant"),
    ('{"status":"success","x":1e999}', "overflows to non-finite"),
    ('{"status":"success","x":-1e999}', "overflows to non-finite"),
    ('{"status":"success"', "malformed JSON"),
])
def test_executor_output_strict_json_fail_closed_row_level(tmp_path, capsys, payload, expected):
    executor = write_payload_executor(tmp_path / "executor", payload)
    root, round_dir, out = make_hardening_case(tmp_path)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["closure_status"] == "not_established"
    assert report["closure_status"] == "not_established"
    variant = report["replay_rows"]["X/run1"]["variants"]["buggy"]
    assert variant["replay"] == "not_established"
    assert variant["match"] is False
    row_replay = rrs.replay_row(executor, tmp_path / "ports/X/buggy.mm", 1)
    assert row_replay["status"] == "not_established"
    assert expected in row_replay["reason"]


def test_executor_output_object_shape_baseline_nonvacuity(tmp_path):
    executor = write_payload_executor(tmp_path / "executor", '{"status":"success","reason":"ok"}')
    root, _round_dir, _out = make_hardening_case(tmp_path)
    replay = rrs.replay_row(executor, root / "ports/X/fixed.mm", 1)
    assert replay["status"] == "executed"
    assert replay["verify_status"] == "success"
    assert rrs.verdict_from_replay(replay) == "proven"


def test_unreadable_port_is_input_invalid_not_write_refused(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    target = tmp_path / "ports/X/buggy.mm"
    force_unreadable(target, monkeypatch)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    report = strict_report(out)
    assert rc == 1
    assert "Traceback" not in captured.out + captured.err
    assert stdout["closure_status"] == "fail_closed"
    assert "write_refused" not in captured.out
    check = report["ports"]["rows"]["X/run1"]["checks"]["buggy.mm"]
    assert check["status"] == "invalid"
    assert "unreadable" in check["problem"]


def test_unreadable_executor_is_input_invalid_not_write_refused(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    executor = write_payload_executor(tmp_path / "executor", '{"status":"success"}')
    force_unreadable(executor, monkeypatch)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    report = strict_report(out)
    assert rc == 1
    assert "Traceback" not in captured.out + captured.err
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert "write_refused" not in captured.out
    assert any("executor unreadable" in problem for problem in report["problems"])


def test_unreadable_manifest_and_recorded_report_controlled_invalid(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    manifest = round_dir / "replay_sidecar_manifest.json"
    force_unreadable(manifest, monkeypatch)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert any("replay_sidecar_manifest.json unreadable" in problem for problem in report["problems"])

    monkeypatch.undo()
    root, round_dir, out = make_hardening_case(tmp_path / "second")
    recorded = round_dir / "report.training.json"
    force_unreadable(recorded, monkeypatch)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert any("recorded report report.training.json unreadable" in problem for problem in report["problems"])


def test_cli_unreadable_executor_strict_json_no_traceback_and_write_vocabulary_only(tmp_path, capsys, monkeypatch):
    root, _round_dir, out = make_hardening_case(tmp_path)
    executor = write_payload_executor(tmp_path / "executor", '{"status":"success"}')
    force_unreadable(executor, monkeypatch)
    rc = rrs.main([
        "--repo", str(root),
        "--round", "evidence/iteration2/roundX",
        "--executor", str(executor),
        "--report", str(out),
    ])
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert "write_refused" not in captured.out
    assert "Traceback" not in captured.out + captured.err
    assert out.exists()


def test_unreadable_z3_lib_is_input_invalid_not_write_refused(tmp_path, capsys, monkeypatch):
    root, round_dir, out = make_hardening_case(tmp_path)
    z3 = tmp_path / "z3-runtime/lib/libz3.so"
    z3.parent.mkdir(parents=True)
    z3.write_bytes(b"z3")
    force_unreadable(z3, monkeypatch)
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    report = strict_report(out)
    assert rc == 1
    assert stdout["closure_status"] == "fail_closed"
    assert report["z3_runtime"]["status"] == "invalid"
    assert "unreadable" in report["z3_runtime"]["problem"]
    assert "write_refused" not in captured.out


def test_unreadable_round_enumeration_controlled_invalid_not_write_refused(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    round_dir.chmod(0)
    try:
        rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    finally:
        round_dir.chmod(0o755)
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert any("round directory unreadable" in problem for problem in report["problems"])
    assert "write_refused" not in captured.out


# ---------- recorded-row coverage closure hardening ----------


def recorded_reference_row(row_id="X", run="1", buggy="refuted", fixed="proven", reference=None):
    return {
        "baseline_label_reference": {
            "artifact_row_reference": reference if reference is not None else f"rows[id={row_id},run={run}]",
            "buggy_outcome": buggy,
            "fixed_outcome": fixed,
        }
    }


def rewrite_recorded_rows(round_dir: Path, rows: list[dict]):
    (round_dir / "report.training.json").write_text(json.dumps({"rows": rows}))


def test_artifact_row_reference_parser_single_source_exact_matrix():
    assert rrs.parse_artifact_row_reference("rows[id=TS01-D01,run=12]") == "TS01-D01/run12"
    for malformed in (
        "",
        "rows[id=X,run=1",
        "rows[id=X, run=1]",
        "rows[id=,run=1]",
        "rows[id=X,run=]",
        "rows[id=X,run=1x]",
        "rows[id=X,run=1 ]",
        "prefix rows[id=X,run=1]",
        "rows[id=X,run=1] suffix",
        "rows[id=X,Y,run=1]",
    ):
        assert rrs.parse_artifact_row_reference(malformed) is None


@pytest.mark.parametrize(
    "rows,expected",
    [
        ([recorded_reference_row(), recorded_reference_row("GHOST")], "has no sidecar port"),
        ([recorded_reference_row(), recorded_reference_row(reference="malformed-reference")], "malformed or unparseable"),
        ([recorded_reference_row(), recorded_reference_row()], "duplicates recorded row id"),
        ([recorded_reference_row(), recorded_reference_row(buggy="proven", fixed="refuted")], "duplicates recorded row id"),
    ],
    ids=["ghost-row", "malformed-reference", "identical-duplicate", "conflicting-duplicate"],
)
def test_recorded_row_coverage_fail_closed_before_replay(tmp_path, capsys, monkeypatch, rows, expected):
    executor = write_executable(tmp_path / "executor", EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    rewrite_recorded_rows(round_dir, rows)
    replay_calls = []
    original_replay_row = rrs.replay_row

    def counted_replay_row(*args):
        replay_calls.append(args)
        return original_replay_row(*args)

    monkeypatch.setattr(rrs, "replay_row", counted_replay_row)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert report["closure_status"] == "fail_closed"
    assert any(expected in problem for problem in report["problems"])
    assert "replay_rows" not in report
    assert replay_calls == []


def test_extra_recorded_row_in_second_report_file_rejected(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    (round_dir / "report.extra.json").write_text(json.dumps({"rows": [recorded_reference_row("GHOST")]}))
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert any("has no sidecar port" in problem for problem in report["problems"])


def test_missing_recorded_row_remains_not_established_not_success(tmp_path, capsys):
    executor = write_executable(tmp_path / "executor", EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path, write_recorded=False)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["closure_status"] == "not_established"
    assert report["closure_status"] == "not_established"
    assert report["replay_coverage"]["rows_replayed"] == 0
    assert report["replay_coverage"]["port_rows_without_recorded_report_row"] == ["X/run1"]


def test_replay_counter_consistency_valid_and_partial(tmp_path, capsys):
    executor = write_executable(tmp_path / "executor", PARTIAL_EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path, rows=("X", "Y"), sleep_rows=("Y",))
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    summary = report["replay_summary"]
    assert summary == {"reproduced": 1, "diverged": 0, "not_established": 1}
    assert sum(summary.values()) == report["replay_coverage"]["rows_replayed"] == len(report["replay_rows"])


def test_coverage_validation_mutation_control_ghost_reopens_byte_identical_success(tmp_path, monkeypatch):
    executor = write_executable(FIXED_VALID_EXECUTOR, EXECUTOR_SOURCE)
    root, round_dir, out = make_hardening_case(tmp_path)
    rows = json.loads((round_dir / "report.training.json").read_text())["rows"]
    rows.append(recorded_reference_row("GHOST"))
    rewrite_recorded_rows(round_dir, rows)
    monkeypatch.setattr(rrs, "validate_recorded_row_coverage", lambda recorded_rows, ports: [])
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    report = strict_report(out)
    assert rc == 0
    assert report["closure_status"] == "compared"
    assert (len(out.read_bytes()), hashlib.sha256(out.read_bytes()).hexdigest()) == VALID_BASELINE_PIN


def test_cli_ghost_recorded_row_controlled_invalid_no_traceback(tmp_path, capsys):
    root, round_dir, out = make_hardening_case(tmp_path)
    rows = json.loads((round_dir / "report.training.json").read_text())["rows"]
    rows.append(recorded_reference_row("GHOST"))
    rewrite_recorded_rows(round_dir, rows)
    rc = rrs.main([
        "--repo", str(root),
        "--round", "evidence/iteration2/roundX",
        "--executor", str(tmp_path / "missing-executor"),
        "--report", str(out),
    ])
    captured = capsys.readouterr()
    stdout = rrs.strict_json_loads_bytes(captured.out.encode(), "stdout")
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert "Traceback" not in captured.out + captured.err
    assert strict_report(out)["status"] == "invalid"


# ---------- recorded measurement outcome vocabulary closure ----------

UNKNOWN_STATUS_EXECUTOR_SOURCE = (
    "#!/usr/bin/env python3\n"
    "import json\n"
    "print(json.dumps({\"status\":\"other\"}))\n"
)


def rewrite_recorded_outcomes(round_dir: Path, buggy_outcome, fixed_outcome):
    report_path = round_dir / "report.training.json"
    report = json.loads(report_path.read_text())
    for row in report["rows"]:
        row["baseline_label_reference"]["buggy_outcome"] = buggy_outcome
        row["baseline_label_reference"]["fixed_outcome"] = fixed_outcome
    report_path.write_text(json.dumps(report))


def test_reconstruction_outcome_vocabulary_is_exactly_iteration2_baseline_vocabulary():
    assert rrs.BASELINE_OUTCOMES is v2schemas.BASELINE_OUTCOMES
    assert rrs.BASELINE_OUTCOMES == {"proven", "refuted", "inconclusive"}


@pytest.mark.parametrize("value,expected_problem", [
    ("not_established", "outside the measurement outcome vocabulary"),
    ("zzz", "outside the measurement outcome vocabulary"),
    ("", "outside the measurement outcome vocabulary"),
    ("Proven", "outside the measurement outcome vocabulary"),
    (None, "outcomes are not strings"),
    (1, "outcomes are not strings"),
    (True, "outcomes are not strings"),
])
def test_recorded_outcome_type_and_vocabulary_closure_controlled_invalid(tmp_path, capsys, value, expected_problem):
    root, round_dir, out = make_hardening_case(tmp_path)
    rewrite_recorded_outcomes(round_dir, value, "proven")
    rc = rrs.close_round(root, round_dir, tmp_path / "missing-executor", out, [], 1)
    stdout = strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    assert stdout["status"] == "invalid"
    assert report["status"] == "invalid"
    assert report["closure_status"] == "fail_closed"
    assert any(expected_problem in problem for problem in report["problems"])
    assert "replay_rows" not in report


@pytest.mark.parametrize("buggy_outcome", sorted(v2schemas.BASELINE_OUTCOMES))
@pytest.mark.parametrize("fixed_outcome", sorted(v2schemas.BASELINE_OUTCOMES))
def test_all_measurement_outcome_vocabulary_values_accepted_as_recorded_input(tmp_path, buggy_outcome, fixed_outcome):
    root, round_dir, _out = make_hardening_case(tmp_path)
    rewrite_recorded_outcomes(round_dir, buggy_outcome, fixed_outcome)
    rows, problems = rrs._load_recorded_rows(round_dir)
    assert problems == []
    assert len(rows) == 1


@pytest.mark.parametrize("outcome", sorted(v2schemas.BASELINE_OUTCOMES))
@pytest.mark.parametrize("executor_source", [
    "#!/usr/bin/env python3\nimport time\ntime.sleep(3)\n",
    UNKNOWN_STATUS_EXECUTOR_SOURCE,
])
def test_replay_not_established_never_reproduces_valid_measurement_outcome(tmp_path, capsys, outcome, executor_source):
    executor = write_executable(tmp_path / "executor", executor_source)
    root, round_dir, out = make_hardening_case(tmp_path)
    rewrite_recorded_outcomes(round_dir, outcome, outcome)
    rc = rrs.close_round(root, round_dir, executor, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 1
    row = report["replay_rows"]["X/run1"]
    assert row["status"] == "not_established"
    assert report["replay_summary"] == {"reproduced": 0, "diverged": 0, "not_established": 1}
    assert report["closure_status"] == "not_established"
    assert all(variant["verdict"] == "not_established" for variant in row["variants"].values())


def test_real_rounds_4_5_6_recorded_rows_have_zero_vocabulary_problems():
    root = Path(__file__).resolve().parents[1]
    observed = {}
    for round_number in (4, 5, 6):
        rows, problems = rrs._load_recorded_rows(root / "evidence/iteration2" / f"round{round_number}")
        vocabulary_problems = [problem for problem in problems if "measurement outcome vocabulary" in problem]
        assert problems == []
        assert vocabulary_problems == []
        observed[round_number] = {
            row["baseline_label_reference"][key]
            for row in rows
            for key in ("buggy_outcome", "fixed_outcome")
        }
    assert observed[4] == {"proven", "refuted"}
    assert observed[5] == {"proven", "refuted"}
    assert observed[6] == {"proven", "refuted", "inconclusive"}


def test_vocabulary_closure_mutation_control_reproduces_vacuous_success(tmp_path, capsys, monkeypatch):
    sleeper = write_executable(tmp_path / "sleep-executor", "#!/usr/bin/env python3\nimport time\ntime.sleep(3)\n")
    root, round_dir, out = make_hardening_case(tmp_path)
    rewrite_recorded_outcomes(round_dir, "not_established", "not_established")
    monkeypatch.setattr(rrs, "BASELINE_OUTCOMES", rrs.BASELINE_OUTCOMES | {"not_established"})
    rc = rrs.close_round(root, round_dir, sleeper, out, [], 1)
    strict_stdout(capsys)
    report = strict_report(out)
    assert rc == 0
    assert report["closure_status"] == "compared"
    assert report["replay_rows"]["X/run1"]["status"] == "reproduced"
    assert report["replay_summary"] == {"reproduced": 1, "diverged": 0, "not_established": 0}
