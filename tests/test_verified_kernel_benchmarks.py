"""Reproduce the canonical evidence and exercise fail-closed consumer checks."""

import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_verified_kernel_benchmarks as runner  # noqa: E402

EVIDENCE = ROOT / "proofs" / "high-performance-verified-benchmarks"
REPORT = ROOT / "docs" / "analysis" / "2026-12-20-high-performance-verified-benchmarks.md"


def cli(*args):
    return subprocess.run(
        [sys.executable, ROOT / "scripts" / "run_verified_kernel_benchmarks.py", *args],
        cwd=ROOT, capture_output=True, text=True, timeout=15,
    )


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def test_fixture_reproduces_committed_bytes(tmp_path):
    out = tmp_path / "fixture.json"
    result = cli("--fixture", "--output", out)
    assert result.returncode == 0, result.stderr
    assert "no native execution, verification or timings" in result.stdout
    assert out.read_bytes() == (EVIDENCE / "fixture.json").read_bytes()
    fixture = json.loads(out.read_bytes())
    assert fixture["mode"] == "fixture" and fixture["live"] is None
    assert [(row["kernel"], row["scale"]) for row in fixture["rows"]] == [
        (kernel, scale) for kernel in ("sum_odds", "interval_count") for scale in (16, 256, 4096)
    ]
    assert [row["ideal"] for row in fixture["rows"] if row["scale"] == 16] == [
        [0, 1, 16, 64, 225, 256], [0, 0, 16, 7, 7, 0],
    ]
    repeat = cli("--fixture", "--output", out)
    assert repeat.returncode == 1
    assert out.read_bytes() == (EVIDENCE / "fixture.json").read_bytes()


def test_report_is_bound_to_both_published_artifacts():
    text = REPORT.read_text(encoding="utf-8")
    section = text.split("## Digest Pins\n", 1)[1].split("\n## ", 1)[0]
    pins = re.findall(r"^\| `([^\x60]+)` \| `([0-9a-f]{64})` \|$", section, re.M)
    assert pins == [
        ((EVIDENCE / name).relative_to(ROOT).as_posix(), digest)
        for digest, name in (line.split() for line in (EVIDENCE / "SHA256SUMS").read_text().splitlines())
    ]
    assert [Path(path).name for path, _ in pins] == ["fixture.json", "live.json"]
    for path, digest in pins:
        raw = (ROOT / path).read_bytes()
        assert sha(raw) == digest
        result = cli("--check", path, "--sha256", digest)
        assert result.returncode == 0, result.stderr
        data = json.loads(raw)
        if data["mode"] == "live":
            assert "not replayed" in result.stdout
            for row in data["rows"]:
                optimized, baseline = (
                    statistics.median(row["arms"][arm]["batch_ns"]) for arm in ("optimized", "baseline")
                )
                assert (f"| {row['kernel']} | {row['scale']} | {optimized} | {baseline} |"
                        f" {baseline / optimized:.2f}x |") in text


def test_original_pin_rejects_one_extra_byte(tmp_path):
    raw = (EVIDENCE / "fixture.json").read_bytes()
    changed = tmp_path / "changed.json"
    changed.write_bytes(raw + b" ")
    result = cli("--check", changed, "--sha256", sha(raw))
    assert result.returncode == 1
    assert "SHA-256 mismatch" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(
    ("edit", "error"),
    [
        (lambda d: d["rows"][0]["arms"].pop("baseline"), "baseline arm missing"),
        (lambda d: d["rows"][0]["arms"]["baseline"]["outputs"].__setitem__(0, False), "canonical reproducible"),
        (lambda d: d["rows"][0]["arms"]["baseline"]["outputs"].__setitem__(0, 1), "canonical reproducible"),
        (lambda d: d["rows"][0]["inputs"].reverse(), "canonical reproducible"),
        (lambda d: d["rows"].reverse(), "canonical reproducible"),
        (lambda d: d["rows"].pop(), "row inventory"),
        (lambda d: d["source_sha256"].__setitem__("driver.c", "0" * 64), "canonical reproducible"),
        (lambda d: d["source_sha256"].__setitem__("../driver.c", "0" * 64), "canonical reproducible"),
        (lambda d: d.__setitem__("claims", {"proof": True}), "canonical reproducible"),
        (lambda d: d.__setitem__("schema", "unknown"), "invalid raw result schema"),
        (lambda d: d.__setitem__("mode", "live"), "invalid live toolchain"),
    ],
)
def test_repinning_does_not_bypass_canonical_contract(tmp_path, edit, error):
    data = json.loads((EVIDENCE / "fixture.json").read_bytes())
    edit(data)
    raw = (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()
    output = tmp_path / "repinned.json"
    output.write_bytes(raw)
    checked = cli("--check", output, "--sha256", sha(raw))
    assert checked.returncode == 1
    assert error in checked.stderr
    assert not checked.stdout


@pytest.mark.parametrize(
    ("raw", "error"),
    [
        (b'{"mode":"fixture","mode":"fixture"}', "duplicate JSON"),
        *((f'{{"x":{number}}}'.encode(), "nonfinite JSON") for number in ("NaN", "Infinity", "-Infinity", "1e999", "1.0")),
        (b'{"x":', "Expecting value"),
        (b'\xff', "utf-8"),
        (b"[" * 10000 + b"0" + b"]" * 10000, "nesting is too deep"),
    ],
)
def test_malformed_json_is_rejected_even_under_a_matching_pin(raw, error):
    with pytest.raises(ValueError, match=error):
        runner.check_result(raw, sha(raw), runner._source_bytes())


@pytest.mark.parametrize("samples", [None, [1] * 6, [True] * 7, [0] * 7, [2**63] * 7])
def test_live_sample_contract(samples):
    data = json.loads((EVIDENCE / "live.json").read_bytes())
    data["rows"][0]["arms"]["baseline"]["batch_ns"] = samples
    raw = runner._canonical(data)
    with pytest.raises(ValueError, match="invalid live timing samples"):
        runner.check_result(raw, sha(raw), runner._source_bytes())


def test_noncanonical_whitespace_with_matching_pin_is_rejected():
    raw = (EVIDENCE / "fixture.json").read_bytes() + b"\n"
    with pytest.raises(ValueError, match="canonical reproducible"):
        runner.check_result(raw, sha(raw), runner._source_bytes())


def test_paths_refuse_traversal_symlinks_and_nonregular_sources(tmp_path):
    raw = (EVIDENCE / "fixture.json").read_bytes()
    source = tmp_path / "source.json"
    source.write_bytes(raw)
    link = tmp_path / "link"
    link.symlink_to(tmp_path, target_is_directory=True)
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    for path, message in (
        (tmp_path / ".." / tmp_path.name / source.name, "parent traversal"),
        (link / source.name, "symlink"),
        (fifo, "not a regular file"),
    ):
        refused = cli("--check", path, "--sha256", sha(raw))
        assert refused.returncode == 1
        assert message in refused.stderr
    output = cli("--fixture", "--output", link / "new.json")
    assert output.returncode == 1
    assert "symlink" in output.stderr
    assert not (tmp_path / "new.json").exists()


def test_native_output_mismatch_cannot_be_published():
    def wrong_outputs(kernel, cases):
        return {"optimized": [-1] * len(cases), "baseline": [-1] * len(cases)}, {}

    with pytest.raises(ValueError, match="native output mismatch"):
        runner._record("live", runner._source_bytes(), run=wrong_outputs)


@pytest.mark.parametrize("name", ["gcc", "tools/gcc", "absolute"])
def test_live_tool_preserves_multicall_symlink_name(tmp_path, monkeypatch, name):
    tools_dir = tmp_path / "tools"
    tools_dir.mkdir()
    multicall = tools_dir / "multicall"
    multicall.write_text(
        "#!/bin/sh\n[ \"${0##*/}\" = gcc ] || exit 1\nprintf '%s\\n' \"$0\"\n", encoding="utf-8",
    )
    multicall.chmod(0o755)
    compiler = tools_dir / "gcc"
    compiler.symlink_to(multicall.name)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", "tools")

    tool = runner._tool(str(compiler) if name == "absolute" else name)
    assert runner._run([tool], work).strip() == str(compiler)


@pytest.mark.parametrize(
    "corrupt",
    [
        lambda cert: cert.__setitem__("all_verified", False),
        lambda cert: cert["atoms"].pop(),
        lambda cert: cert["atoms"][0].__setitem__("name", "interval_count"),
        lambda cert: cert["atoms"][0].__setitem__("z3_check_result", "unknown"),
        lambda cert: cert["atoms"][0]["spec_validation_result"].__setitem__("is_satisfiable", False),
        lambda cert: cert["atoms"][0]["spec_validation_result"].__setitem__("checked_ensures", 0),
    ],
)
def test_source_verification_rejects_incomplete_or_vacuous_evidence(corrupt):
    cert = {
        "file": "kernels.mm",
        "all_verified": True,
        "atoms": [
            {"name": name, "status": "verified", "z3_check_result": "unsat", "encoding": "int",
             "effects": [], "dependencies": [],
             "spec_validation_result": {"is_satisfiable": True, "checked_requires": True, "checked_ensures": 3}}
            for name in ("sum_odds", "interval_count")
        ],
    }
    assert runner._check_certificate(cert) == {"sum_odds": "unsat", "interval_count": "unsat"}
    corrupt(cert)
    with pytest.raises(ValueError, match="Mumei certificate"):
        runner._check_certificate(cert)
