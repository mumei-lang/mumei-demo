import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates/github-actions/contract-erosion.yml"
FIXTURES = ROOT / "tests/fixtures/erosion_ci"


@pytest.fixture(scope="module")
def workflow():
    return yaml.load(TEMPLATE.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


@pytest.fixture(scope="module")
def mumei_bin():
    configured = os.environ.get("MUMEI_BIN")
    binary = Path(configured) if configured else ROOT.parent / "mumei/target/debug/mumei"
    if not binary.exists() and configured is None and os.environ.get("CI") != "true":
        pytest.skip("standalone checkout has no sibling mumei binary; set MUMEI_BIN to a built CLI")
    assert binary.is_file() and os.access(binary, os.X_OK), f"mumei is not executable: {binary}"
    return binary.resolve()


def test_erosion_workflow_structure(workflow):
    assert workflow["on"] == "pull_request"
    assert workflow["permissions"] == {"contents": "read"}
    install, checkout, compare = workflow["jobs"]["erosion"]["steps"]
    assert checkout["uses"].startswith("actions/checkout@")
    assert checkout["with"] == {"fetch-depth": "2", "persist-credentials": "false"}
    assert compare["env"] == {
        "BASE_SHA": "${{ github.event.pull_request.base.sha }}",
        "HEAD_SHA": "${{ github.event.pull_request.head.sha }}",
    }
    for step in (install, compare):
        assert step["shell"] == "bash"
        subprocess.run(["bash", "-n", "-c", step["run"]], check=True, timeout=10)


@pytest.mark.parametrize(
    ("candidate", "exit_code", "expected_markdown"),
    [
        ("preserved.mm", 0, ("## Contract erosion: PASS", "**Eroded:** 0", "| adjust | preserved |")),
        (
            "eroded.mm",
            1,
            (
                "## Contract erosion: FAIL",
                "**Eroded:** 3",
                "| Atom | Status | Detail | Next Check / Counterexample |",
                "| adjust | **post_weakened** |",
                "| validate | **ensures_unsat** |",
                "| store | **trust_added** |",
                "| store | **effects_widened** |",
            ),
        ),
        (None, 4, ("## Contract erosion: report could not be generated (exit 4)",)),
    ],
    ids=["preserved", "eroded", "input-error-with-stdout"],
)
def test_workflow_compares_pr_head_and_base(
    workflow, mumei_bin, tmp_path, candidate, exit_code, expected_markdown
):
    job = workflow["jobs"]["erosion"]
    repo = tmp_path / "repo"
    repo.mkdir()
    env = dict(
        os.environ,
        GIT_AUTHOR_NAME="Erosion workflow fixture",
        GIT_AUTHOR_EMAIL="test@example.invalid",
        GIT_COMMITTER_NAME="Erosion workflow fixture",
        GIT_COMMITTER_EMAIL="test@example.invalid",
    )

    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=repo, env=env, check=True, capture_output=True, text=True, timeout=10
        ).stdout.strip()

    git("init", "--initial-branch=base")
    contract_file = job["env"]["CONTRACT_FILE"]
    contract = repo / contract_file
    contract.parent.mkdir(parents=True)
    shutil.copyfile(FIXTURES / "baseline.mm", contract)
    git("add", "--", contract_file)
    git("commit", "-m", "Base contracts")
    base_sha = git("rev-parse", "HEAD")
    git("switch", "-c", "pr")
    if candidate is None:
        contract.unlink()
    else:
        shutil.copyfile(FIXTURES / candidate, contract)
    git("add", "-A")
    git("commit", "-m", "Candidate contracts")
    head_sha = git("rev-parse", "HEAD")
    git("switch", "base")
    git("merge", "--no-ff", "--no-edit", "pr")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    launcher = bin_dir / "mumei"
    stdout_sentinel = "fixture dependency log (not a Markdown report)"
    if candidate is None:
        launcher.write_text(
            '#!/bin/bash\nprintf "%s\\n" "$EROSION_TEST_STDOUT"\nexec "$EROSION_TEST_BIN" "$@"\n',
            encoding="utf-8",
        )
        launcher.chmod(0o755)
    else:
        launcher.symlink_to(mumei_bin)

    summary = tmp_path / "summary.md"
    result = subprocess.run(
        ["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", job["steps"][-1]["run"]],
        cwd=repo,
        env=dict(
            env,
            PATH=f"{bin_dir}{os.pathsep}{env['PATH']}",
            BASE_SHA=base_sha,
            HEAD_SHA=head_sha,
            CONTRACT_FILE=contract_file,
            RUNNER_TEMP=str(tmp_path),
            GITHUB_STEP_SUMMARY=str(summary),
            EROSION_TEST_BIN=str(mumei_bin),
            EROSION_TEST_STDOUT=stdout_sentinel,
        ),
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == exit_code, result.stderr
    assert git("rev-parse", "HEAD") == head_sha
    markdown = summary.read_text(encoding="utf-8")
    for expected in expected_markdown:
        assert expected in markdown
    if candidate is None:
        assert "erosion input error:" in result.stderr
        report, = tmp_path.glob("erosion.*.md")
        assert stdout_sentinel in report.read_text(encoding="utf-8")
        assert stdout_sentinel not in markdown
