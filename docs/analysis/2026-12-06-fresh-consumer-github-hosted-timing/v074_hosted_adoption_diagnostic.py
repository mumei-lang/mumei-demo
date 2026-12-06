"""Execute the separately preregistered hosted-delivery diagnostic."""

import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from v074_hosted_adoption_measure import ARTIFACT, PIN, REPO, WORKFLOW

HEAD = "9264b31ac67b97ddcd7466f5fa0c73b2029aa3ef"
TREE = "e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce"


def diagnostic(run):
    run.mkdir()
    consumer, evidence = run / "consumer", run / "evidence"
    timeline = {
        "sandbox": REPO, "template_commit": PIN, "head_sha": HEAD,
        "already_seeded": True, "run_id": None, "stop_reached": False, "phases": {},
    }

    def mark(name):
        timestamp = datetime.now(UTC).isoformat()
        timeline["phases"][name] = {"utc": timestamp, "elapsed_ns": time.monotonic_ns() - start}

    def gh(*args):
        return subprocess.check_output(["gh", *args, "-R", REPO], text=True, timeout=75)

    phase = "clone"
    start = time.monotonic_ns()
    mark("start")
    try:
        subprocess.run(["git", "clone", f"https://github.com/{REPO}.git", str(consumer)], check=True)
        mark("cloned")
        phase = "pin_check"
        head, tree = subprocess.check_output(
            ["git", "-C", str(consumer), "rev-parse", "HEAD", "HEAD^{tree}"], text=True
        ).splitlines()
        if (head, tree) != (HEAD, TREE):
            raise ValueError("checkout differs from already-seeded pin")
        mark("pin_checked")
        phase = "dispatch"
        gh("workflow", "run", WORKFLOW, "--ref", "main")
        mark("dispatched")
        phase = "discovery"
        deadline = time.monotonic() + 120
        while True:
            runs = json.loads(gh(
                "run", "list", "--workflow", WORKFLOW, "--commit", HEAD,
                "--event", "workflow_dispatch", "--limit", "5", "--json", "databaseId",
            ) or "[]")
            if len(runs) > 1:
                raise ValueError("more than one matching workflow_dispatch run")
            if runs:
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(phase)
            time.sleep(2)
        timeline["run_id"] = int(runs[0]["databaseId"])
        run_id = str(timeline["run_id"])
        mark("run_discovered")
        phase = "watch"
        deadline = time.monotonic() + 1800
        while True:
            state = json.loads(gh("run", "view", run_id, "--json", "status,conclusion"))
            if state["status"] == "in_progress" and "observed_in_progress" not in timeline["phases"]:
                mark("observed_in_progress")
            if state["status"] == "completed":
                break
            if time.monotonic() >= deadline:
                raise TimeoutError(phase)
            time.sleep(3)
        timeline["run_conclusion"] = state["conclusion"]
        mark("run_completed")
        if state["conclusion"] != "success":
            raise ValueError(f"workflow concluded {state['conclusion']}")
        phase = "download"
        gh("run", "download", run_id, "--name", ARTIFACT, "--dir", str(evidence))
        mark("artifact_downloaded")
        phase = "checker"
        result = subprocess.run(
            [sys.executable, "verify_audit_artifact.py", str(evidence)],
            cwd=consumer, capture_output=True, check=False,
        )
        mark("checker_completed")
        (run / "checker.json").write_bytes(result.stdout)
        (run / "checker.stderr").write_bytes(result.stderr)
        result.check_returncode()
        if json.loads(result.stdout)["status"] != "validated":
            raise ValueError("checker did not report validated")
        timeline["stop_reached"] = True
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        mark("first_failure")
        timeline["failure"] = {"phase": phase, "type": type(exc).__name__}
        raise
    finally:
        (run / "timeline.json").write_text(json.dumps(timeline, indent=2) + "\n")


if __name__ == "__main__":
    diagnostic(Path(sys.argv[1]).resolve())
