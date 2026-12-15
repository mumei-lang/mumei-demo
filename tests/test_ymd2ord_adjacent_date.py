import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SOURCE = Path(__file__).resolve().parents[1] / "scenarios" / "real_migration_ymd2ord" / "mumei"


@pytest.fixture
def verifier(tmp_path):
    binary = os.environ.get("MUMEI_BIN") or shutil.which("mumei")
    if not binary:
        pytest.skip("set MUMEI_BIN to run the R7 solver checks")
    callee = tmp_path / "ymd2ord.mm"
    shutil.copyfile(SOURCE / callee.name, callee)

    def verify(path, *args):
        report = tmp_path / "report.json"
        report.unlink(missing_ok=True)
        process = subprocess.run(
            [str(Path(binary).resolve()), "verify", str(path), "--json", *args],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
        )
        assert report.is_file(), process.stdout + process.stderr
        return process, json.loads(report.read_text(encoding="utf-8"))

    certificate = tmp_path / ".proof-cert.json"
    process, _ = verify(callee, "--proof-cert", "--output", str(certificate))
    assert_verified(process)
    assert certificate.is_file()
    return verify


def verify_adjacent(verifier, tmp_path, *, ensures=None, caller=""):
    target = tmp_path / "adjacent_date.mm"
    text = (SOURCE / target.name).read_text(encoding="utf-8")
    if ensures is not None:
        old = "ensures: result == ordinal.ymd2ord_epoch_day(year_a, month_a, day_a) + 1;"
        assert text.count(old) == 1
        text = text.replace(old, f"ensures: {ensures};")
    target.write_text(text + caller, encoding="utf-8")
    return verifier(target)


def assert_verified(process):
    assert process.returncode == 0, process.stdout + process.stderr


def test_r7_relation_is_proved_on_reachable_inputs(verifier, tmp_path):
    process, _ = verifier(tmp_path / "ymd2ord.mm")
    assert_verified(process)
    process, report = verify_adjacent(verifier, tmp_path)
    assert_verified(process)
    assert report["atom"] == "adjacent_epoch_day"
    assert report["context_reachability"] == "reachable"
    assert report["skipped_clauses"] == 0
    assert [outcome["outcome"] for outcome in report["ensures_outcomes"]] == ["proved"]


@pytest.mark.parametrize(
    ("ensures", "diagnostic"),
    [
        ("false", "inconsistent with requires"),
        ("result == ordinal.ymd2ord_epoch_day(year_a, month_a, day_a) + 2", "Postcondition violated"),
    ],
    ids=["nonvacuity", "wrong-delta"],
)
def test_r7_wrong_postconditions_are_rejected(verifier, tmp_path, ensures, diagnostic):
    process, report = verify_adjacent(verifier, tmp_path, ensures=ensures)
    assert process.returncode == 1, process.stdout + process.stderr
    assert report["atom"] == "adjacent_epoch_day"
    assert report["status"] == "failed"
    assert diagnostic in report["reason"]


def caller_for(dates):
    return f"""
atom check_pair() -> i64
  requires: true;
  ensures: true;
  body: {{ adjacent_epoch_day({dates}) }}
"""


@pytest.mark.parametrize(
    "dates",
    [
        "1970, 1, 1, 1970, 1, 2",
        "2024, 4, 30, 2024, 5, 1",
        "2100, 2, 28, 2100, 3, 1",
        "2000, 2, 28, 2000, 2, 29",
        "2000, 2, 29, 2000, 3, 1",
        "9998, 12, 31, 9999, 1, 1",
    ],
)
def test_r7_admits_adjacent_pairs(verifier, tmp_path, dates):
    process, report = verify_adjacent(verifier, tmp_path, caller=caller_for(dates))
    assert_verified(process)
    assert report["atom"] == "check_pair"
    assert report["status"] == "success"


@pytest.mark.parametrize(
    "dates",
    [
        "2024, 4, 29, 2024, 5, 1",
        "1970, 1, 2, 1970, 1, 1",
        "2100, 2, 28, 2100, 2, 29",
        "9999, 12, 31, 10000, 1, 1",
    ],
)
def test_r7_rejects_nonadjacent_or_out_of_domain_pairs(verifier, tmp_path, dates):
    process, report = verify_adjacent(verifier, tmp_path, caller=caller_for(dates))
    assert process.returncode == 1, process.stdout + process.stderr
    assert report["atom"] == "check_pair"
    assert report["status"] == "failed"
    assert "precondition (requires) not satisfied" in process.stdout
