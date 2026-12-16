from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from native_chain_coverage import sha256, verify_coverage  # noqa: E402

MUMEI_REPO = Path(os.environ.get("MUMEI_REPO", ROOT.parent / "mumei"))
MUMEI_BIN = Path(os.environ.get("MUMEI_BIN", MUMEI_REPO / "target/debug/mumei"))
pytestmark = pytest.mark.skipif(not MUMEI_BIN.is_file(), reason="requires a Mumei integration build")


def invoke(*args, exit_code=0):
    proc = subprocess.run([str(MUMEI_BIN.resolve()), "native-bundle", *map(str, args)],
                          capture_output=True, timeout=120)
    assert proc.returncode == exit_code, proc.stderr.decode()
    return proc.stdout


def save(path, raw):
    path.write_bytes(raw)
    return path, sha256(raw)


def build(work, text, *options, source_name="app.mm"):
    source = work / source_name
    source.write_text(text, encoding="utf-8")
    bundle = work / "bundle"
    invoke("build", source, "-o", bundle, *options)
    build_id = sha256((bundle / "native-bundle.json").read_bytes())
    return bundle, source, build_id


def coverage_args(binding):
    bundle, source, build_id = binding
    return bundle, source, "--expected-build-id", build_id


def cli_consumer(binding, matrix, *options):
    bundle, source, build_id = binding
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/evidence_completeness_matrix.py"),
         "--native-bundle", str(bundle), "--source", str(source), "--expected-build-id", build_id,
         "--chain-coverage", *map(str, matrix), *map(str, options)],
        capture_output=True, text=True, timeout=15,
    )


def test_real_matrix_round_trip_and_rejects_missing_tampered_and_forged_evidence(tmp_path):
    binding = build(tmp_path, "atom main() -> i64 requires: true; ensures: result == 6; body: { 6 };")
    anchor = coverage_args(binding)
    reports = []
    for label, command, extra in (
        ("llvm", "recheck-llvm", []),
        ("machine", "recheck-machine-tv", ["--independent-semantics", "required"]),
        ("acceptance", "accept-object", []),
    ):
        report = save(tmp_path / f"{label}.json", invoke(command, *anchor, "--json", *extra))
        reports.extend([f"--{label}-evidence", *report])
    raw = invoke("chain-coverage", *anchor, *reports)
    pin = save(tmp_path / "coverage.json", raw)
    out = tmp_path / "inventory.json"
    proc = cli_consumer(binding, pin, *reports, "--json-out", out)
    assert proc.returncode == 0, proc.stderr
    emitted = json.loads(out.read_bytes())
    assert emitted["schema"] == "mumei-demo.evidence-completeness-matrix/v1"
    assert emitted["native_chain_coverage"] == {"sha256": pin[1], "matrix": json.loads(raw)}
    row = emitted["native_chain_coverage"]["matrix"]["atoms"]["main"]
    assert row["hir_mir"]["status"] == "unchecked"
    assert {row[stage]["status"] for stage in
            ("source", "llvm_tv", "machine_lift", "independent_semantics", "native_acceptance")} == {"verified"}

    assert "row mismatch" in cli_consumer(binding, pin).stderr
    assert "digest mismatch" in cli_consumer(binding, (pin[0], "0" * 64), *reports).stderr
    forged = json.loads(raw)
    forged["atoms"]["main"]["hir_mir"]["status"] = "verified"
    forged_pin = save(tmp_path / "forged.json", json.dumps(forged).encode())
    assert "row mismatch" in cli_consumer(binding, forged_pin, *reports).stderr
    forged["schema_version"] += "-future"
    drift = save(tmp_path / "drift.json", json.dumps(forged).encode())
    assert "unsupported chain coverage schema" in cli_consumer(binding, drift, *reports).stderr
    reports[1].write_bytes(b"{}")
    assert "digest mismatch" in cli_consumer(binding, pin, *reports).stderr
    reports[1].unlink()
    assert "not a regular evidence file" in cli_consumer(binding, pin, *reports).stderr


@pytest.mark.parametrize("source_name", ["app.mm", "app"])
def test_real_multifile_closure_checks_live_and_archived_members(tmp_path, source_name):
    helper = tmp_path / "helper.mm"
    body = "atom helper(x: i64) -> i64 requires: x > 0; ensures: result == x + 1; body: { x + 1 };"
    helper.write_text(body, encoding="utf-8")
    binding = build(tmp_path, 'import "helper" as h;\n'
                    "atom main() -> i64 requires: true; ensures: result == 6; body: { h::helper(5) };",
                    source_name=source_name)
    raw = invoke("chain-coverage", *coverage_args(binding))
    pin = save(tmp_path / "coverage.json", raw)
    source = binding[1]
    original = source.read_bytes()
    inputs = verify_coverage(pin, *binding)["source_inputs"]
    assert inputs == {"app.mm": sha256(original), "helper.mm": sha256(body.encode())}
    if source_name == "app":
        source.with_suffix(".mm").write_bytes(original)
        source.write_bytes(b"\n" + original)
        with pytest.raises(ValueError, match="source closure mismatch: app.mm"):
            verify_coverage(pin, *binding)
        source.write_bytes(original)
    helper.write_text("\n" + body, encoding="utf-8")
    with pytest.raises(ValueError, match="source closure mismatch: helper.mm"):
        verify_coverage(pin, *binding)
    helper.write_text(body, encoding="utf-8")
    (binding[0] / "sources" / "helper.mm").write_text("\n" + body, encoding="utf-8")
    with pytest.raises(ValueError, match="source closure mismatch: helper.mm"):
        verify_coverage(pin, *binding)


def test_real_machine_unknown_is_distinct_from_an_absent_check(tmp_path):
    fixture = MUMEI_REPO / "tests/fixtures/go02_d01_fixed.mm"
    binding = build(tmp_path, fixture.read_text(encoding="utf-8") +
                    "\natom main() -> i64 requires: true; ensures: true; body: { percentileAt(100, 99) };")
    anchor = coverage_args(binding)
    machine = save(tmp_path / "machine.json", invoke("recheck-machine-tv", *anchor, "--json", exit_code=3))
    unknown = save(tmp_path / "unknown.json", invoke("chain-coverage", *anchor, "--machine-evidence", *machine))
    absent = save(tmp_path / "absent.json", invoke("chain-coverage", *anchor))
    assert verify_coverage(unknown, *binding, machine=machine)["atoms"]["percentileAt"]["machine_lift"]["status"] == "unknown"
    assert verify_coverage(absent, *binding)["atoms"]["percentileAt"]["machine_lift"]["status"] == "unchecked"


def test_real_bounded_sum_stops_at_llvm_tv(tmp_path):
    fixture = MUMEI_REPO / "docs/evidence/machine-tv/2026-12-16-w5-2/fixed_module.mm.txt"
    opt = "--enable-bounded-aggregates"
    binding = build(tmp_path, fixture.read_text(encoding="utf-8"), opt)
    anchor = coverage_args(binding)
    llvm = save(tmp_path / "llvm.json", invoke("recheck-llvm", *anchor, "--json", opt))
    pin = save(tmp_path / "bounded.json", invoke("chain-coverage", *anchor, opt, "--llvm-evidence", *llvm))
    row = verify_coverage(pin, *binding, llvm=llvm)["atoms"]["overtime_minutes"]
    assert row["source"]["status"] == row["llvm_tv"]["status"] == "verified"
    assert row["llvm_tv"]["domain"]["scope"]["kind"] == "bounded"
    assert row["machine_lift"]["status"] == row["independent_semantics"]["status"] == "unchecked"
    with pytest.raises(ValueError, match="outside the bounded-aggregate profile"):
        verify_coverage(pin, *binding, llvm=llvm, machine=llvm)
