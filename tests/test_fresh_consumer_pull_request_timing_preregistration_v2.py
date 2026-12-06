"""Recheck the corrected preregistration and exercise the harness offline."""

import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAPTURE = ROOT / "docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2"
PREREG = "45548a097e3f8a6cfe2e1cb7da7314dc9e0bb3e6"


def test_v2_keeps_v1_commands_except_repo_and_reference_tree_lookup():
    v1_path = CAPTURE.relative_to(ROOT).as_posix().removesuffix("-v2") + ".md"
    v1 = subprocess.check_output(["git", "show", f"{PREREG}:{v1_path}"], cwd=ROOT, text=True)
    expected = "".join(re.findall(r"```bash\n(.*?)```", v1, re.S))
    expected = expected.replace("mumei-fresh-consumer-sandbox-2", "mumei-fresh-consumer-sandbox-3")
    expected = expected.replace(
        'git ls-tree -r "$tree" > "$OUT/template-tree.txt"',
        'git -C "$DEMO" ls-tree -r "$tree" > "$OUT/template-tree.txt"',
    )
    assert (CAPTURE / "measure.sh").read_text() == expected


def test_v2_digest_pins_match_published_bytes():
    report = CAPTURE.with_suffix(".md").read_text()
    assert "No hosted measurement has been run." in report
    pins = re.findall(r"^\| `([^`]+)` \| `([a-f0-9]{64})` \| (\d+) \|$", report, re.M)
    assert len(pins) == 3 and {name for name, _, _ in pins} == {"measure.sh", "dry_run.py", "dry-run.txt"}
    for name, digest, size in pins:
        data = (CAPTURE / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        assert len(data) == int(size)


def test_v2_harness_reproduces_offline_dry_run(tmp_path):
    transcript = subprocess.check_output(
        [sys.executable, str(CAPTURE / "dry_run.py"), str(tmp_path)], cwd=ROOT,
    )
    assert transcript == (CAPTURE / "dry-run.txt").read_bytes()
