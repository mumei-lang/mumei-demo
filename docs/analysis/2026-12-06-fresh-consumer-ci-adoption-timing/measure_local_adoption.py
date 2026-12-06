"""Time the checked-in consumer template through pinned composite shell steps."""

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import yaml

TEMPLATE = Path(__file__).resolve().parents[3] / "templates" / "audit-only-starter"
ACTION = Path(".github/actions/mumei-audit")


def measure(run: Path, source: Path, python: Path, mumei: Path, std: Path):
    run.mkdir()
    capture = run / "capture"
    capture.mkdir()
    consumer = run / "consumer"
    agent = run / "agent"
    runner_temp = run / "runner"
    runner_temp.mkdir()
    outputs = run / "github-output"
    github_env = run / "github-env"
    outputs.touch()
    github_env.touch()
    env = {
        name: os.environ[name]
        for name in ("HOME", "PATH", "UV_CACHE_DIR")
        if name in os.environ
    }
    env.update(
        PATH=f"{python.parent}:{env['PATH']}",
        UV_PYTHON=str(python),
        UV_PYTHON_DOWNLOADS="never",
        GITHUB_ENV=str(github_env),
        GITHUB_OUTPUT=str(outputs),
        GITHUB_WORKSPACE=str(consumer),
        GITHUB_STEP_SUMMARY=str(run / "step-summary"),
        RUNNER_TEMP=str(runner_temp),
        MUMEI_BIN=str(mumei),
        MUMEI_STD_PATH=str(std),
        PYTHON_DOTENV_DISABLED="1",
    )
    milestones = {"start": 0}
    start = time.monotonic_ns()

    def mark(name):
        milestones[name] = time.monotonic_ns() - start

    subprocess.run(["git", "init", "-q", "--initial-branch=main", str(consumer)], check=True, env=env)
    shutil.copytree(TEMPLATE, consumer, dirs_exist_ok=True)
    workflow = yaml.safe_load((consumer / ".github/workflows/mumei-audit.yml").read_text())
    audit_step = next(
        step for step in workflow["jobs"]["audit"]["steps"]
        if step.get("uses", "").startswith(f"mumei-lang/mumei-agent/{ACTION.as_posix()}@")
    )
    pin = audit_step["uses"].split("@", 1)[1]
    if not re.fullmatch(r"[0-9a-f]{40}", pin):
        raise ValueError("the action must be pinned to a full commit SHA")
    mark("template_adopted")

    archive = subprocess.check_output(["git", "-C", str(source), "archive", pin], env=env)
    with tarfile.open(fileobj=io.BytesIO(archive)) as package:
        package.extractall(agent, filter="data")
    action_path = agent / ACTION
    action = yaml.safe_load((action_path / "action.yml").read_text())
    steps = {step["name"]: step for step in action["runs"]["steps"]}
    inputs = {name: field.get("default", "") for name, field in action["inputs"].items()}
    inputs.update(audit_step["with"])
    env.update(audit_step["env"])
    env["ACTION_REF"] = pin

    def execute(name, extra=None):
        step = steps[name]
        step_env = env | (extra or {})
        for var, expression in step.get("env", {}).items():
            match = re.fullmatch(r"\$\{\{ inputs(?:\['([^']+)'\]|\.([\w-]+)) \}\}", expression)
            if match:
                step_env[var] = str(inputs[match[1] or match[2]])
            elif var not in step_env:
                raise ValueError(f"unmapped action environment variable: {var}")
        script = step["run"].replace("${{ github.action_path }}", str(action_path))
        subprocess.run(
            ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", script],
            cwd=consumer, env=step_env, check=True,
        )
        env.update(line.split("=", 1) for line in github_env.read_text().splitlines())

    execute("Start timing")
    execute("Locate bundled mumei-agent source")
    execute("Capture action revision for evidence verifier pinning")
    execute("Install mumei-agent dependencies")
    execute("Finish setup timing")
    mark("setup_completed")
    execute("Run mumei-agent audit")
    execute("Check SARIF artifact")
    action_outputs = dict(line.split("=", 1) for line in outputs.read_text().splitlines())
    execute("Write step summary and timing outputs", {"AUDIT_EXIT_CODE": action_outputs["audit_exit_code"]})
    execute("Emit annotations for active findings")
    mark("audit_completed")

    shutil.copytree(env["ACTION_STATE"], run / "artifact-copy")
    shutil.copyfile(run / "artifact-copy/audit.json", capture / "audit.json")
    shutil.copyfile(run / "artifact-copy/audit.sarif", capture / "audit.sarif")
    verify_step = workflow["jobs"]["verify-downloaded-evidence"]["steps"][-1]
    shutil.copytree(run / "artifact-copy", consumer / "evidence")
    with (capture / "artifact-check.json").open("wb") as output:
        subprocess.run(
            ["bash", "-eo", "pipefail", "-c", verify_step["run"]],
            cwd=consumer, env=env, stdout=output, check=True,
        )
    mark("artifact_checked")
    shutil.copyfile(outputs, capture / "action-outputs.txt")
    (capture / "timing.json").write_text(json.dumps({
        "clock": "monotonic_ns",
        "milestones_ns": milestones,
        "threshold_ns": 600_000_000_000,
        "hosted_run": "not_reached",
    }, indent=2) + "\n")


if __name__ == "__main__":
    measure(*(Path(arg).resolve() for arg in sys.argv[1:]))
