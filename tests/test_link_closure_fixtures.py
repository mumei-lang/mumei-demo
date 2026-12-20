from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_link_closure_fixtures.py"
sys.path.insert(0, str(SCRIPT.parent))

import run_link_closure_fixtures as lane  # noqa: E402


@pytest.fixture(scope="module")
def cases(tmp_path_factory):
    binary = os.environ.get("MUMEI_BIN")
    if not binary:
        pytest.skip("set MUMEI_BIN to a built CLI with native-bundle accept-link")
    real_tmp = tmp_path_factory.mktemp("link-closure-scratch")
    alias = real_tmp.with_name(f"{real_tmp.name}-alias")
    alias.symlink_to(real_tmp, target_is_directory=True)
    proc = subprocess.run(
        [sys.executable, str(SCRIPT), "--mumei-bin", binary],
        cwd=ROOT,
        env={**os.environ, "TMPDIR": str(alias)},
        capture_output=True,
        text=True,
        timeout=5 * lane.TIMEOUT_SECONDS + 10,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    return json.loads(proc.stdout)


@pytest.mark.parametrize(
    ("case", "exit_code", "outcome", "freshness", "effects", "reason"),
    [
        ("fresh", 0, "accepted", "checked", "checked", None),
        ("stale_dependency", 1, "rejected", "inconsistent", "unchecked", "stale_dependency"),
        ("unprovided_effect", 1, "rejected", "checked", "inconsistent", "unprovided_effect"),
    ],
)
def test_fixture_report_from_real_binary(cases, case, exit_code, outcome, freshness, effects, reason):
    result = cases[case]
    assert result["exit_code"] == exit_code
    report = result["report"]
    assert report["schema_version"] == "mumei.native-link-closure/v1"
    assert report["profile"] == "mumei.native-multifile-no-external-effects/v1"
    assert report["outcome"] == outcome
    assert report["dependency_freshness"] == freshness
    assert report["effect_closure"] == effects
    assert report["reason"] == reason
    assert report["module_verified"] is (case == "fresh")
    assert report["linked_verified"] is (case == "fresh")
    assert report["contract_coherence"] == "unchecked"
    assert report["runtime_region_isolation"] == "unchecked"


def test_stale_check_reuses_the_fresh_bundle_pin(cases):
    assert set(cases) == {"fresh", "stale_dependency", "unprovided_effect"}
    fresh_id = cases["fresh"]["report"]["build_id"]
    assert cases["stale_dependency"]["report"]["build_id"] == fresh_id
    assert cases["unprovided_effect"]["report"]["build_id"] != fresh_id


@pytest.mark.parametrize(
    ("stdout", "message"),
    [
        (b"", "no valid report"),
        (b"not JSON", "no valid report"),
        (b"[]", "unsupported report"),
        (b'{"schema_version":"other"}', "unsupported report"),
        (b'{"schema_version":"mumei.native-link-closure/v1","build_id":"other"}', "fixture build ID"),
    ],
)
def test_reports_with_invalid_transport_or_identity_are_not_collected(monkeypatch, tmp_path, stdout, message):
    monkeypatch.setattr(lane, "_run", lambda *_: subprocess.CompletedProcess([], 1, stdout, b""))
    with pytest.raises(RuntimeError, match=message):
        lane._collect(tmp_path / "mumei", tmp_path, "app.mm", "0" * 64)


@pytest.mark.parametrize(
    ("exit_code", "outcome"),
    [(-9, "accepted"), (2, "rejected"), (1, "accepted"), (0, "rejected"), (1, None)],
)
def test_report_must_match_process_exit_status(monkeypatch, tmp_path, exit_code, outcome):
    report = {"schema_version": lane.SCHEMA, "build_id": "0" * 64}
    if outcome is not None:
        report["outcome"] = outcome
    monkeypatch.setattr(
        lane, "_run", lambda *_: subprocess.CompletedProcess([], exit_code, json.dumps(report).encode(), b"")
    )
    with pytest.raises(RuntimeError, match="does not match the process exit status"):
        lane._collect(tmp_path / "mumei", tmp_path, "app.mm", "0" * 64)


def test_inconclusive_report_is_collected_without_reclassifying_it(monkeypatch, tmp_path):
    report = {"schema_version": lane.SCHEMA, "build_id": "0" * 64, "outcome": "inconclusive"}
    monkeypatch.setattr(lane, "_run", lambda *_: subprocess.CompletedProcess([], 3, json.dumps(report).encode(), b""))
    assert lane._collect(tmp_path / "mumei", tmp_path, "app.mm", "0" * 64) == {"exit_code": 3, "report": report}


def test_child_record_symlink_is_refused(monkeypatch, tmp_path):
    target = tmp_path / "outside.json"
    target.write_text("{}", encoding="utf-8")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "native-bundle.json").symlink_to(target)
    monkeypatch.setattr(lane, "_run", lambda *_: subprocess.CompletedProcess([], 0, b"", b""))
    with pytest.raises(RuntimeError, match="readable regular record"):
        lane._build(tmp_path / "mumei", tmp_path, "app.mm", "helpers.mm")
