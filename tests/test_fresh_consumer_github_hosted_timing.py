"""Recheck the two recorded hosted adoption attempts offline."""

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path

import pytest

CAPTURE = (
    Path(__file__).resolve().parents[1] / "docs" / "analysis"
    / "2026-12-06-fresh-consumer-github-hosted-timing"
)
PIN = "0480b67a65072b56ab60263c6a5c60bf262e4309"
SANDBOX_HEAD = "9264b31ac67b97ddcd7466f5fa0c73b2029aa3ef"


def read(name):
    return json.loads((CAPTURE / name).read_bytes())


@pytest.mark.parametrize(
    ("attempt", "heading", "preregistered", "failure", "milestones"),
    [
        (
            "attempt-1",
            "Attempt 1: empty sandbox",
            "2026-12-06T09:12:10Z",
            {"phase": "registration", "type": "JSONDecodeError"},
            {
                "start": "Start before clone",
                "cloned": "Clone completed",
                "template_copied": "Template copied",
                "committed": "Commit created",
                "pushed": "Push completed",
                "first_failure": "Stopped at workflow registration lookup",
            },
        ),
        (
            "diagnostic",
            "Separate diagnostic: already-seeded sandbox",
            "2026-12-06T09:12:48Z",
            {"phase": "dispatch", "type": "CalledProcessError"},
            {
                "start": "Start before clone",
                "cloned": "Clone completed",
                "pin_checked": "Pinned tree checked",
                "first_failure": "Dispatch denied",
            },
        ),
    ],
)
def test_report_rows_match_distinct_failed_attempts(attempt, heading, preregistered, failure, milestones):
    report = CAPTURE.with_suffix(".md").read_text()
    section = report.split(f"## {heading}\n", 1)[1].split("\n## ", 1)[0]
    timing = read(f"{attempt}-timeline.json")
    assert timing["template_commit"] == PIN
    assert timing["head_sha"] == SANDBOX_HEAD
    assert timing["stop_reached"] is False
    assert timing["run_id"] is None
    assert timing["failure"] == failure
    assert timing.get("already_seeded", False) is (attempt == "diagnostic")
    assert set(timing["phases"]) == set(milestones)
    assert preregistered in section
    prior_time = datetime.fromisoformat(preregistered)
    prior_ns = -1
    for key, row in milestones.items():
        phase = timing["phases"][key]
        utc = datetime.fromisoformat(phase["utc"])
        elapsed_ns = phase["elapsed_ns"]
        assert utc > prior_time
        assert elapsed_ns > prior_ns
        assert f"| {row} | {utc.strftime('%H:%M:%S.%f')} | {elapsed_ns / 1e9:.3f} |" in section
        prior_time = utc
        prior_ns = elapsed_ns


def test_report_does_not_claim_a_run_or_a_ten_minute_success():
    report = CAPTURE.with_suffix(".md").read_text()
    assert "**Result: `not_reached`.**" in report
    assert "Neither elapsed failure time is a ten-minute adoption result." in report
    assert read("attempt-1-timeline.json")["target_ns"] == 600_000_000_000
    assert f"/tree/{PIN}/templates/audit-only-starter" in report
    assert "an actor with Actions write/dispatch permission" in report
    assert read("sandbox-runs.json") == {"total_count": 0, "workflow_runs": []}
    workflow, = read("sandbox-workflows.json")["workflows"]
    assert workflow["path"] == ".github/workflows/mumei-audit.yml"
    assert workflow["state"] == "active"
    assert "JSONDecodeError: Expecting value: line 1 column 1 (char 0)" in (
        CAPTURE / "attempt-1.log"
    ).read_text()
    diagnostic = (CAPTURE / "diagnostic.log").read_text()
    assert "HTTP 403: Resource not accessible by integration" in diagnostic
    assert f"{workflow['url']}/dispatches" in diagnostic


def test_published_capture_bytes_match_report_pins():
    report = CAPTURE.with_suffix(".md").read_text()
    section = report.split("## Digest pins\n", 1)[1]
    rows = re.findall(r"^\| `([^`]+)` \| `([a-f0-9]{64})` \| (\d+) \|$", section, re.M)
    pins = {name: (digest, int(size)) for name, digest, size in rows}
    assert len(rows) == len(pins)
    assert set(pins) == {
        "attempt-1-preregistration.md", "diagnostic-preregistration.md", "attempt-1-timeline.json",
        "diagnostic-timeline.json", "attempt-1.log", "diagnostic.log", "sandbox-runs.json",
        "sandbox-workflows.json", "v074_hosted_adoption_measure.py", "v074_hosted_adoption_diagnostic.py",
    }
    for name, (digest, size) in pins.items():
        data = (CAPTURE / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        assert len(data) == size
        assert b"/home/ubuntu/" not in data
