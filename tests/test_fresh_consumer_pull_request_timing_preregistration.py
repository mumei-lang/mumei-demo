"""Check the consumer timing preregistration without touching its sandbox."""

import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = ROOT / "docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration.md"
TEMPLATE = "templates/audit-only-starter"


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def test_pinned_template_tree_and_input_bytes():
    doc = PROTOCOL.read_text()
    pin, tree = re.search(r"post-#762 main commit `([a-f0-9]{40})`,\s+tree `([a-f0-9]{40})`", doc).groups()
    assert git("rev-parse", f"{pin}:{TEMPLATE}").decode().strip() == tree
    assert f"/tree/{pin}/{TEMPLATE}" in doc
    assert f"\npin={pin}\ntree={tree}\n" in doc
    seed_hash = hashlib.sha256(b"# Fresh consumer sandbox\n").hexdigest()
    source, = re.findall(r"```python\n(.*?)```", doc, re.S)
    source_hash = hashlib.sha256(source.encode()).hexdigest()
    assert f"`{seed_hash}`" in doc and f"{seed_hash} CONSUMER.md" in doc
    assert f"`{source_hash}`" in doc and f"{source_hash} src/example.py" in doc
    assert git("show", f"{pin}:{TEMPLATE}/src/example.py") == source.encode()
    assert b"on: [pull_request, workflow_dispatch]" in git("show", f"{pin}:{TEMPLATE}/.github/workflows/mumei-audit.yml")


def test_timed_commands_use_pr_event_and_local_validation():
    doc = PROTOCOL.read_text()
    setup, measure, capture = re.findall(r"```bash\n(.*?)```", doc, re.S)
    subprocess.run(["bash", "-n"], input=setup + measure + capture, text=True, check=True)
    assert "step clone git clone" in setup
    assert setup.index("step seed-push") < setup.index("step template-push") < setup.index("step pr-create")
    assert 'gh api --method POST "repos/$repo/pulls"' in setup
    assert "-f event=pull_request" in measure
    assert 'select(.run_attempt == 1)' in measure
    assert "step artifact-download gh run download" in measure
    assert measure.index("step artifact-download") < measure.index("step checker")
    assert 'jq -e \'.status == "validated"\'' in measure
    assert not re.search(r"\bgh workflow run\b|/dispatches\b|\bgh run rerun\b", setup + measure + capture)
    assert "at most 600 seconds" in doc
    assert "no_sources_audited" in doc and "not_reached" in doc
    for filename in ("timeline.json", "pr.json", "run.json", "jobs.log", "artifact.zip", "checker.json"):
        assert f"$OUT/{filename}" in setup + measure + capture
