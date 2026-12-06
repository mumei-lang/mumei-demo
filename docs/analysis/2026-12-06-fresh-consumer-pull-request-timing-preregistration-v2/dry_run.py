"""Exercise the v2 harness with file-only Git and mocked GitHub responses."""

import io
import json
import os
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parents[2]
FIXTURE = HERE.parent / "2026-12-06-fresh-consumer-ci-adoption-timing"
REPO = "mumei-lang/mumei-fresh-consumer-sandbox-3"
RUN = "42"
ARTIFACT = "mumei-audit-evidence"


def evidence_zip():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as archive:
        for name in ("audit.json", "audit.sarif"):
            archive.writestr(zipfile.ZipInfo(name), (FIXTURE / name).read_bytes())
    return buf.getvalue()


def mock_gh(args):
    out = Path(os.environ["OUT"])
    api = f"repos/{REPO}"
    run = f"{api}/actions/runs/{RUN}"
    workflow = ".github/workflows/mumei-audit.yml"
    if args == ["api", api, "--jq", "[.default_branch,.visibility] | @tsv"]:
        print("main\tpublic")
        label = "repository metadata"
    elif args[:3] == ["api", "--method", "POST"]:
        assert args[3:] == [
            f"{api}/pulls", "-f", "base=main", "-f", "head=consumer-audit",
            "-F", "draft=false", "-f", "title=Adopt Mumei audit CI",
            "-f", "body=Install the pinned audit-only starter.",
        ]
        sha = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
        remote = subprocess.check_output(["git", "ls-remote", "origin", "refs/heads/consumer-audit"], text=True)
        assert remote.split() == [sha, "refs/heads/consumer-audit"]
        print(json.dumps({"head": {"sha": sha, "ref": "consumer-audit"}, "base": {"ref": "main"}, "draft": False}))
        label = "pull request opened after branch push"
    elif args[:4] == ["api", "--method", "GET", f"{api}/actions/runs"]:
        sha = json.loads((out / "pr.json").read_bytes())["head"]["sha"]
        assert args[4:] == ["-f", "event=pull_request", "-f", "branch=consumer-audit", "-f", f"head_sha={sha}",
                            "-F", "per_page=100"]
        if not (out / "mock-polled").exists():
            (out / "mock-polled").touch()
            print('{"workflow_runs":[]}')
            label = "pull_request poll pending"
        else:
            row = {"id": int(RUN), "event": "pull_request", "head_branch": "consumer-audit", "head_sha": sha,
                   "path": f"{workflow}@refs/pull/1/merge", "run_attempt": 1}
            other = dict(row, id=43, path=".github/workflows/other.yml@refs/pull/1/merge")
            print(json.dumps({"workflow_runs": [other, row]}))
            label = "pull_request poll with @ref path and unrelated workflow"
    elif args == ["run", "watch", RUN, "--repo", REPO, "--interval", "2"]:
        print("fixture run completed")
        label = "matching run watched"
    elif args == ["api", run]:
        print('{"run_attempt":1,"status":"completed","conclusion":"success"}')
        label = "completed first run metadata"
    elif args == ["run", "download", RUN, "--repo", REPO, "--name", ARTIFACT, "--dir", str(out / "evidence")]:
        with zipfile.ZipFile(io.BytesIO(evidence_zip())) as archive:
            archive.extractall(out / "evidence")
        label = "artifact downloaded from mock ZIP and extracted"
    elif args == ["api", "--paginate", "--slurp", f"{run}/attempts/1/jobs?per_page=100"]:
        print('[{"jobs":[{"id":1,"name":"fixture audit","status":"completed"}]}]')
        label = "first-attempt jobs captured"
    elif args == ["run", "view", RUN, "--repo", REPO, "--attempt", "1", "--log"]:
        print("fixture job log")
        label = "first-attempt job log captured"
    elif args == ["api", f"{run}/artifacts?per_page=100"]:
        print(json.dumps({"artifacts": [{"name": ARTIFACT, "id": 70, "expired": False}]}))
        label = "artifact listing captured"
    elif args == ["api", f"{api}/actions/artifacts/70/zip"]:
        sys.stdout.buffer.write(evidence_zip())
        label = "raw mock artifact ZIP captured"
    else:
        raise AssertionError(f"unrecognized mock gh call: {args!r}")
    with (out / "mock-calls.txt").open("a") as log:
        print(label, file=log)


def dry_run(root):
    remote, out, bin_dir = (root / name for name in ("bare.git", "capture", "bin"))
    bin_dir.mkdir()
    mock = bin_dir / "gh"
    mock.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{Path(__file__).resolve()}" --mock-gh "$@"\n')
    mock.chmod(0o700)
    env = {
        "PATH": f"{bin_dir}:{os.environ['PATH']}",
        "HOME": str(root),
        "LC_ALL": "C",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_ALLOW_PROTOCOL": "file",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": f"url.{remote.as_uri()}.insteadOf",
        "GIT_CONFIG_VALUE_0": f"https://github.com/{REPO}.git",
        "DEMO": str(DEMO),
        "OUT": str(out),
    }
    subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(remote)], env=env,
                   check=True, capture_output=True)
    subprocess.run(["bash", str(HERE / "measure.sh")], env=env, check=True, capture_output=True)
    timeline = json.loads((out / "timeline.json").read_bytes())
    events = [event["event"] for event in timeline]
    phases = ("clone", "seed-commit", "seed-push", "template-copy", "template-commit", "template-push", "pr-create",
              "run-discovery", "run-watch", "run-metadata", "artifact-download", "checker")
    assert events == [f"{phase}-{suffix}" for phase in phases for suffix in ("start", "completed")]
    assert not (out / "preflight-refs.txt").read_bytes()
    tree = (out / "template-tree.txt").read_bytes()
    assert tree and tree == (out / "consumer-template-tree.txt").read_bytes()
    assert (out / "run-discovery.stdout").read_text().strip() == RUN
    with zipfile.ZipFile(out / "artifact.zip") as archive:
        assert set(archive.namelist()) == {"audit.json", "audit.sarif"}
        for name in archive.namelist():
            assert archive.read(name) == (out / "evidence" / name).read_bytes() == (FIXTURE / name).read_bytes()
    checker = json.loads((out / "checker.json").read_bytes())
    assert checker == {"status": "validated", "sarif_runs": 1, "sarif_results": 0}
    return (
        "DRY RUN ONLY — file:// Git, mocked GitHub; no hosted measurement\n"
        "Preflight: empty bare repo, main/public metadata fixture\n"
        f"Completed phases: {', '.join(phases)}\n"
        "Template comparison: identical modes and blob IDs\n"
        f"{(out / 'mock-calls.txt').read_text()}"
        "ZIP members match the extracted audit.json and audit.sarif fixtures byte for byte\n"
        f"Independent checker: {json.dumps(checker, sort_keys=True)}\n"
    )


if __name__ == "__main__":
    if sys.argv[1] == "--mock-gh":
        mock_gh(sys.argv[2:])
    else:
        with tempfile.TemporaryDirectory(dir=sys.argv[1], prefix="v074-pr-v2-dry-") as directory:
            print(dry_run(Path(directory).resolve()), end="")
