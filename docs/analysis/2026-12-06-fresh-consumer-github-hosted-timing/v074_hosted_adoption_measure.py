"""Execute the preregistered hosted adoption timing once."""

import io
import json
import shutil
import subprocess
import sys
import tarfile
import time
from datetime import UTC, datetime
from pathlib import Path

REPO = "mumei-lang/mumei-fresh-consumer-sandbox"
PIN = "0480b67a65072b56ab60263c6a5c60bf262e4309"
TEMPLATE = "templates/audit-only-starter"
ARTIFACT = "mumei-audit-evidence"
WORKFLOW = "mumei-audit.yml"


def measure(run, demo):
    run.mkdir()
    consumer = run / "consumer"
    evidence = run / "evidence"
    timeline = {
        "sandbox": REPO, "template_commit": PIN, "phases": {},
        "target_ns": 600_000_000_000, "run_id": None, "stop_reached": False,
    }
    start = None
    phase = "clone"

    def mark(name):
        elapsed = time.monotonic_ns() - start
        timeline["phases"][name] = {"utc": datetime.now(UTC).isoformat(), "elapsed_ns": elapsed}

    def git(*args):
        return subprocess.check_output(["git", "-C", str(consumer), *args], text=True).strip()

    def gh(*args):
        return subprocess.check_output(["gh", *args, "-R", REPO], text=True, timeout=75)

    def until(timeout, interval, check):
        deadline = time.monotonic() + timeout
        while True:
            result = check()
            if result:
                return result
            if time.monotonic() >= deadline:
                raise TimeoutError(phase)
            time.sleep(interval)

    def capture_run():
        return json.loads(gh("run", "view", run_id, "--json", "status,conclusion"))

    try:
        start = time.monotonic_ns()
        mark("start")
        subprocess.run(
            ["git", "clone", f"https://github.com/{REPO}.git", str(consumer)], check=True
        )
        mark("cloned")
        phase = "template_copy"
        archive = subprocess.check_output(["git", "-C", str(demo), "archive", PIN, TEMPLATE])
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(run / "template", filter="data")
        shutil.copytree(run / "template" / TEMPLATE, consumer, dirs_exist_ok=True)
        mark("template_copied")

        phase = "commit"
        git("symbolic-ref", "HEAD", "refs/heads/main")
        git("add", "--", ".github/workflows/mumei-audit.yml", ".gitignore",
            "README.md", "src/example.py", "verify_audit_artifact.py")
        git("commit", "-m", "Adopt the pinned audit-only starter")
        timeline["head_sha"] = git("rev-parse", "HEAD")
        mark("committed")
        phase = "push"
        git("push", "origin", "HEAD:refs/heads/main")
        mark("pushed")

        phase = "registration"
        until(120, 2, lambda: any(
            row["path"] == f".github/workflows/{WORKFLOW}"
            for row in json.loads(gh("workflow", "list", "--json", "path"))
        ))
        mark("workflow_registered")
        phase = "dispatch"
        gh("workflow", "run", WORKFLOW, "--ref", "main")
        mark("dispatched")
        phase = "discovery"

        def find_run():
            runs = json.loads(gh(
                "run", "list", "--workflow", WORKFLOW, "--commit", timeline["head_sha"],
                "--event", "workflow_dispatch", "--limit", "5", "--json", "databaseId",
            ))
            if len(runs) > 1:
                raise ValueError("more than one matching workflow_dispatch run")
            return runs[0]["databaseId"] if runs else None

        run_id = str(until(120, 2, find_run))
        timeline["run_id"] = int(run_id)
        mark("run_discovered")
        phase = "watch"
        def completed():
            state = capture_run()
            if state["status"] == "in_progress" and "observed_in_progress" not in timeline["phases"]:
                mark("observed_in_progress")
            return state if state["status"] == "completed" else None

        state = until(1800, 3, completed)
        timeline["run_conclusion"] = state["conclusion"]
        mark("run_completed")
        if state["conclusion"] != "success":
            raise ValueError(f"workflow concluded {state['conclusion']}")
        phase = "download"
        mark("download_started")
        gh("run", "download", run_id, "--name", ARTIFACT, "--dir", str(evidence))
        mark("artifact_downloaded")
        phase = "checker"
        result = subprocess.run(
            [sys.executable, "verify_audit_artifact.py", str(evidence)], cwd=consumer,
            capture_output=True, check=False,
        )
        checkpoint = time.monotonic_ns()
        checkpoint_utc = datetime.now(UTC).isoformat()
        (run / "checker.json").write_bytes(result.stdout)
        result.check_returncode()
        if json.loads(result.stdout)["status"] != "validated":
            raise ValueError("checker did not report validated")
        timeline["phases"]["checked"] = {"utc": checkpoint_utc, "elapsed_ns": checkpoint - start}
        timeline["stop_reached"] = True
    except (OSError, ValueError, TimeoutError, subprocess.SubprocessError) as exc:
        mark("first_failure")
        timeline["failure"] = {"phase": phase, "type": type(exc).__name__}
        raise
    finally:
        (run / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n")


if __name__ == "__main__":
    measure(*(Path(arg).resolve() for arg in sys.argv[1:]))
