"""Recheck the preregistered sandbox-2 attempt without contacting GitHub."""

import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "docs/analysis/2026-12-06-fresh-consumer-pull-request-timing"
PREREG = "45548a097e3f8a6cfe2e1cb7da7314dc9e0bb3e6"


def test_report_milestones_match_captured_timeline():
    report = CAPTURE.with_suffix(".md").read_text()
    timeline = json.loads((CAPTURE / "timeline.json").read_bytes())
    phases = ("clone", "seed-commit", "seed-push", "template-copy", "template-commit")
    assert [row["event"] for row in timeline] == [
        *(f"{phase}-{suffix}" for phase in phases for suffix in ("start", "completed")),
        "local-failed",
    ]
    rows = re.findall(r"^\| `([\w-]+)` \| (\d\d:\d\d:\d\d\.\d{6}) \| (\d+\.\d{3}) \|$", report, re.M)
    start = timeline[0]["monotonic_ns"]
    expected = []
    for i, row in enumerate(timeline):
        timestamp = datetime.fromisoformat(row["utc"])
        assert timestamp.date().isoformat() == "2026-12-06"
        elapsed = row["monotonic_ns"] - start
        assert row["elapsed_ns"] == elapsed
        if i:
            assert elapsed > timeline[i - 1]["elapsed_ns"]
        if not i or not row["event"].endswith("-start"):
            expected.append((row["event"], timestamp.strftime("%H:%M:%S.%f"), f"{elapsed / 1e9:.3f}"))
    assert rows == expected
    assert f"**{expected[-1][2]} seconds**" in report
    assert "**Result: `not_reached`.**" in report


def test_captured_failure_preceded_template_push_and_matches_merged_protocol():
    report = CAPTURE.with_suffix(".md").read_text()
    prereg_path = CAPTURE.relative_to(ROOT).as_posix() + "-preregistration.md"
    assert f"/blob/{PREREG}/{prereg_path}" in report
    prereg = subprocess.check_output(["git", "show", f"{PREREG}:{prereg_path}"], cwd=ROOT, text=True)
    command_lines = "".join(re.findall(r"```bash\n(.*?)```", prereg, re.S)).splitlines()
    line, code = re.fullmatch(r"line=(\d+) exit=(\d+)\n", (CAPTURE / "local.exit").read_text()).groups()
    assert f"`line={line} exit={code}`" in report
    assert code == "128"
    assert command_lines[int(line) - 1] == 'git ls-tree -r "$tree" > "$OUT/template-tree.txt"'
    assert "fatal: not a tree object" in (CAPTURE / "local.stderr").read_text()
    assert "fatal: not a tree object" in report
    assert (CAPTURE / "template-tree.txt").read_bytes() == b""
    assert (CAPTURE / "preflight.tsv").read_bytes() == b"main\tpublic\n"
    assert (CAPTURE / "preflight-refs.txt").read_bytes() == b""
    assert "HEAD -> main" in (CAPTURE / "seed-push.stderr").read_text()
    for unreached in ("template-push.stdout", "pr.json", "run.json", "jobs.log", "artifact.zip", "checker.json"):
        assert not (CAPTURE / unreached).exists()


def test_published_capture_bytes_match_digest_pins():
    report = CAPTURE.with_suffix(".md").read_text().split("## Digest pins\n", 1)[1]
    rows = re.findall(r"^\| `([^`/]+)` \| `([a-f0-9]{64})` \| (\d+) \|$", report, re.M)
    names = {name for name, _, _ in rows}
    assert len(rows) == len(names) == 17
    assert names == {file.name for file in CAPTURE.iterdir() if file.name != ".gitattributes"}
    for name, digest, size in rows:
        data = (CAPTURE / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        assert len(data) == int(size)
        assert b"/home/" not in data and b"git-manager.devin.ai" not in data
