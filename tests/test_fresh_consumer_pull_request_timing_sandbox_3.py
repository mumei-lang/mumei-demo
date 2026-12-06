"""Recheck the successful sandbox-3 hosted adoption result offline."""

import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-sandbox-3"
REPORT = CAPTURE.with_suffix(".md")
REPO = "mumei-lang/mumei-fresh-consumer-sandbox-3"
PROTOCOL = "5b575fb0d73e5929222c8eb4a1f15fa545e5f416"
TEMPLATE = "b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194:templates/audit-only-starter"


def payload(name):
    return json.loads((CAPTURE / name).read_bytes())


def pin(data):
    return {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def test_all_published_captures_match_the_report_bound_manifest():
    report = REPORT.read_text()
    manifest_pin = pin((CAPTURE / "pins.json").read_bytes())
    assert f"| `pins.json` | `{manifest_pin['sha256']}` | {manifest_pin['bytes']:,} |" in report
    manifest = payload("pins.json")
    files = {p.relative_to(CAPTURE).as_posix() for p in CAPTURE.rglob("*") if p.is_file()}
    assert len(manifest) == 52 and set(manifest) == files - {".gitattributes", "pins.json"}
    for name, metadata in manifest.items():
        data = (CAPTURE / name).read_bytes()
        assert pin(data) == {k: v for k, v in metadata.items() if k != "original"}
        assert not any(marker in data for marker in (
            b"/home/ubuntu", b"/home/runner", b"/opt/hostedtoolcache", b"git-manager.devin.ai",
            b"productionresultssa1.blob.core.windows.net",
        ))
        assert not re.search(rb"gh[pousr]_[a-z0-9]{15,}|github_pat_[a-z0-9_]{15,}|https?://[^\s\x1b\"]+[?&](?:sig|x-amz-signature|token)=", data, re.I)
    for key in (
        "pre-clock/probe.log", "pre-clock/post-probe-repo.json", "pre-clock/post-probe-commits.json",
        "timeline.json", "pr.json", "run.json", "jobs.json", "jobs.log", "artifacts.json", "checker.json", "artifact.zip",
    ):
        label = "`artifact.zip` (redacted)" if key == "artifact.zip" else f"`{key}`"
        assert f"| {label} | `{manifest[key]['sha256']}` | {manifest[key]['bytes']:,} |" in report


def test_preclock_probe_and_measured_timeline_match_the_report():
    report = REPORT.read_text()
    meta = payload("pre-clock/post-probe-repo.json")
    assert meta == {"full_name": REPO, "size": 0, "visibility": "public", "default_branch": "main"}
    commits = payload("pre-clock/post-probe-commits.json")
    assert commits["status"] == "409" and commits["message"] == "Git Repository is empty."
    assert (CAPTURE / "pre-clock/post-probe-refs.txt").read_bytes() == b""
    assert (CAPTURE / "preflight-refs.txt").read_bytes() == b""
    probe = (CAPTURE / "pre-clock/probe.log").read_text()
    assert f"git push --dry-run https://github.com/{REPO}.git HEAD:refs/heads/main" in probe
    assert probe.endswith("exit=0\n")
    template_tree = (CAPTURE / "template-tree.txt").read_bytes()
    assert template_tree and template_tree == (CAPTURE / "consumer-template-tree.txt").read_bytes()
    harness_path = CAPTURE.relative_to(ROOT).as_posix().removesuffix("-sandbox-3") + "-preregistration-v2/measure.sh"
    harness = subprocess.check_output(["git", "show", f"{PROTOCOL}:{harness_path}"], cwd=ROOT)
    assert f"`{pin(harness)['sha256']}`" in report

    timeline = payload("timeline.json")
    assert timeline[0]["event"] == "clone-start" and timeline[-1]["event"] == "checker-completed"
    assert [step["event"] for step in timeline] == [
        f"{phase}-{suffix}"
        for phase in ("clone", "seed-commit", "seed-push", "template-copy", "template-commit", "template-push",
                      "pr-create", "run-discovery", "run-watch", "run-metadata", "artifact-download", "checker")
        for suffix in ("start", "completed")
    ]
    expected_rows = []
    previous = -1
    for step in timeline:
        stamp = datetime.fromisoformat(step["utc"])
        elapsed = step["monotonic_ns"] - timeline[0]["monotonic_ns"]
        assert stamp.date().isoformat() == "2026-12-06" and elapsed == step["elapsed_ns"] and elapsed > previous
        previous = elapsed
        if step == timeline[0] or step["event"].endswith("-completed"):
            expected_rows.append((step["event"], stamp.strftime("%H:%M:%S.%f"), f"{elapsed / 1e9:.3f}"))
    rows = re.findall(r"^\| `([\w-]+)` \| (\d\d:\d\d:\d\d\.\d{6}) \| (\d+\.\d{3}) \|$", report, re.M)
    assert rows == expected_rows
    assert 0 < previous <= 600_000_000_000
    assert f"`validated` after {expected_rows[-1][-1]} seconds." in report


def test_pull_request_run_jobs_and_download_are_bound():
    report = REPORT.read_text()
    pr = payload("pr.json")
    run = payload("run.json")
    assert not pr["draft"] and pr["base"]["ref"] == "main" and pr["head"]["ref"] == "consumer-audit"
    assert run["event"] == "pull_request" and run["run_attempt"] == 1 and run["conclusion"] == "success"
    assert run["path"].split("@", 1)[0] == ".github/workflows/mumei-audit.yml"
    assert run["head_sha"] == pr["head"]["sha"]
    assert str(run["id"]) == (CAPTURE / "run-discovery.stdout").read_text().strip()
    assert all(value in report for value in (pr["html_url"], run["html_url"], pr["head"]["sha"], pr["base"]["sha"]))
    assert f"| Run `created_at` (queue-time proxy) | {run['created_at'][11:19]} |" in report
    assert f"| Run `run_started_at` | {run['run_started_at'][11:19]} |" in report
    jobs = {job["name"]: job for page in payload("jobs.json") for job in page["jobs"]}
    assert set(jobs) == {"audit", "verify-downloaded-evidence"}
    for key, label in (("audit", "Audit"), ("verify-downloaded-evidence", "Hosted evidence-check")):
        job = jobs[key]
        assert job["run_id"] == run["id"] and job["conclusion"] == "success"
        assert f"| {label} job started / completed | {job['started_at'][11:19]} / {job['completed_at'][11:19]} |" in report
    hosted, = payload("artifacts.json")["artifacts"]
    assert hosted["name"] == "mumei-audit-evidence" and hosted["workflow_run"]["id"] == run["id"]
    assert f"artifact `{hosted['id']}`" in report
    original = payload("pins.json")["artifact.zip"]["original"]
    assert original == {"sha256": hosted["digest"].removeprefix("sha256:"), "bytes": hosted["size_in_bytes"]}
    assert f"| Original ZIP (kept private) | `{original['sha256']}` | {original['bytes']:,} |" in report

    downloaded = CAPTURE / "downloaded"
    with zipfile.ZipFile(CAPTURE / "artifact.zip") as archive:
        files = {p.relative_to(downloaded).as_posix() for p in downloaded.rglob("*") if p.is_file()}
        assert len(archive.namelist()) == len(files) == 8 and set(archive.namelist()) == files
        assert all(archive.read(name) == (downloaded / name).read_bytes() for name in files)
    checker = subprocess.check_output(
        ["git", "show", f"{TEMPLATE}/verify_audit_artifact.py"], cwd=ROOT, text=True,
    )
    observed = subprocess.check_output([sys.executable, "-c", checker, str(downloaded)])
    assert observed == (CAPTURE / "checker.json").read_bytes()
    assert json.loads(observed) == {"status": "validated", "sarif_runs": 1, "sarif_results": 0}
