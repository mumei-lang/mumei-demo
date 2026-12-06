"""Recheck the audit-only starter and its first local adoption capture."""

import hashlib
import json
import re
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "templates" / "audit-only-starter"
CAPTURE = ROOT / "docs" / "analysis" / "2026-12-06-fresh-consumer-ci-adoption-timing"
WORKFLOW = Path(".github/workflows/mumei-audit.yml")
VERIFY = runpy.run_path(str(STARTER / "verify_audit_artifact.py"))["verify"]
ARTIFACTS = ("action-outputs.txt", "artifact-check.json", "audit.json", "audit.sarif", "timing.json")


def load(name):
    return json.loads((CAPTURE / name).read_bytes())


def test_starter_copies_as_a_private_repo_safe_audit_only_workflow(tmp_path):
    consumer = tmp_path / "consumer"
    shutil.copytree(STARTER, consumer)
    workflow = (consumer / WORKFLOW).read_text()
    assert re.search(r"mumei-lang/mumei-agent/\.github/actions/mumei-audit@[0-9a-f]{40}$", workflow, re.M)
    assert re.findall(r"uses: actions/(checkout|download-artifact)@[0-9a-f]{40}\s+# ", workflow) == [
        "checkout", "checkout", "download-artifact"
    ]
    assert workflow.count("persist-credentials: false") == 2
    assert "permissions:\n  contents: read\n" in workflow
    assert workflow.count("permissions:") == 1
    assert "${{ secrets." not in workflow
    assert 'upload-sarif: "false"' in workflow
    assert "security-events:" not in workflow
    assert 'LLM_API_KEY: ""' in workflow and 'OPENAI_API_KEY: ""' in workflow
    assert "audit-args: --fail-on high-confidence" in workflow
    assert "migration-execution-output" not in workflow and "--baseline" not in workflow
    assert (consumer / re.search(r"code-file: (\S+)", workflow)[1]).is_file()
    assert "if: always() && needs.audit.result != 'cancelled'" in workflow
    assert "actions/download-artifact@" in workflow
    assert workflow.count("mumei-audit-evidence") == 2
    assert "/.mumei-audit/" in (consumer / ".gitignore").read_text()

    evidence = consumer / "evidence"
    evidence.mkdir()
    for name in ("audit.json", "audit.sarif"):
        shutil.copyfile(CAPTURE / name, evidence / name)
    command = re.search(r"run: (python3 verify_audit_artifact.py evidence)$", workflow, re.M)[1]
    result = subprocess.run(
        [sys.executable, *command.split()[1:]], cwd=consumer, capture_output=True, check=True
    )
    assert result.stdout == (CAPTURE / "artifact-check.json").read_bytes()


def test_envelope_validation_does_not_depend_on_a_passing_audit(tmp_path):
    audit = load("audit.json")
    audit["verification_status"] = "refuted"
    audit["finding_counts"]["code"] = 1
    (tmp_path / "audit.json").write_text(json.dumps(audit))
    shutil.copyfile(CAPTURE / "audit.sarif", tmp_path / "audit.sarif")
    assert VERIFY(tmp_path)["status"] == "validated"


@pytest.mark.parametrize("change", [None, "missing_status", "different_error", "missing_sarif_error"])
def test_no_matching_sources_is_a_distinct_error_artifact_outcome(tmp_path, change):
    audit = load("audit.json")
    audit.update(
        success=False, verification_status=None, total_files=0, file_results=[],
        errors=["no supported source-code files found in directory: input"],
    )
    audit["finding_counts"]["errors"] = 1
    sarif = load("audit.sarif")
    sarif["runs"][0]["results"] = [{"ruleId": "mumei.audit/audit-error", "level": "error"}]
    if change == "missing_status":
        del audit["verification_status"]
    elif change == "different_error":
        audit["errors"] = ["audit failed for another reason"]
    elif change == "missing_sarif_error":
        sarif["runs"][0]["results"] = []
    (tmp_path / "audit.json").write_text(json.dumps(audit))
    (tmp_path / "audit.sarif").write_text(json.dumps(sarif))
    if change is None:
        assert VERIFY(tmp_path) == {
            "status": "no_sources_audited", "sarif_runs": 1, "sarif_results": 1,
        }
    else:
        with pytest.raises(ValueError, match="invalid verification_status|missing its operational error evidence"):
            VERIFY(tmp_path)


@pytest.mark.parametrize(
    ("name", "replacement", "error"),
    [
        ("audit.json", None, "missing regular file"),
        (
            "audit.json",
            b'{"verification_status":"verified","finding_counts":'
            b'{"code":true,"confirmed":0,"spec":0,"model_limitations":0,"errors":0}}',
            "invalid finding_counts",
        ),
        ("audit.json", b'{"verification_status":"unknown"}', "invalid verification_status"),
        ("audit.json", b'{"verification_status":"verified","finding_counts":{"unrelated":0}}',
         "invalid finding_counts"),
        ("audit.json", b'{"verification_status":"refuted","verification_status":"verified"}',
         "duplicate JSON object key"),
        ("audit.json", b'{"extra":NaN}', "non-finite JSON number"),
        ("audit.json", b"{", "Expecting property name"),
        ("audit.sarif", b"{}", "not a SARIF 2.1.0 report"),
        ("audit.sarif", b'{"version":"2.1.0","runs":[{"results":[]}]}', "missing the Mumei audit driver"),
        (
            "audit.sarif",
            b'{"version":"2.1.0","runs":[{"tool":{"driver":{"name":"mumei-agent audit"}},'
            b'"results":[{"ruleId":" "}]}]}',
            "invalid results",
        ),
    ],
)
def test_envelope_checker_rejects_missing_and_corrupt_artifacts(tmp_path, name, replacement, error):
    for artifact in {"audit.json", "audit.sarif"} - {name}:
        shutil.copyfile(CAPTURE / artifact, tmp_path / artifact)
    if replacement is not None:
        (tmp_path / name).write_bytes(replacement)
    with pytest.raises(ValueError, match=error):
        VERIFY(tmp_path)


def test_envelope_checker_does_not_follow_artifact_symlinks(tmp_path):
    (tmp_path / "audit.json").symlink_to(CAPTURE / "audit.json")
    with pytest.raises(ValueError, match="missing regular file"):
        VERIFY(tmp_path)


def test_checker_cli_fails_closed_on_missing_sarif(tmp_path):
    shutil.copyfile(CAPTURE / "audit.json", tmp_path / "audit.json")
    result = subprocess.run(
        [sys.executable, str(STARTER / "verify_audit_artifact.py"), str(tmp_path)],
        capture_output=True,
        check=False,
    )
    assert result.returncode == 1
    assert result.stdout == b""
    assert b"missing regular file: audit.sarif" in result.stderr


def test_report_recomputes_timing_result_and_capture_pins():
    report = CAPTURE.with_suffix(".md").read_text()
    timing = load("timing.json")
    milestones = timing["milestones_ns"]
    assert timing["clock"] == "monotonic_ns"
    assert milestones["start"] == 0
    rows = {
        "template_adopted": "Fresh repo initialized and template copied",
        "setup_completed": "Action shell dependency setup completed",
        "audit_completed": "Audit, SARIF check, summary and annotations completed",
        "artifact_checked": "Independent artifact check completed",
    }
    previous = 0
    for key, row in rows.items():
        elapsed = milestones[key]
        assert type(elapsed) is int and elapsed > previous
        assert f"| {row} | {elapsed / 1e9:.3f} |" in report
        previous = elapsed
    threshold = timing["threshold_ns"]
    assert 0 < previous <= threshold == 600_000_000_000
    assert f"**Result: {previous / 1e9:.3f} seconds against the {threshold // 10**9}-second local target.**" in report
    assert timing["hosted_run"] == "not_reached"
    assert "**The 10-minute GitHub-hosted adoption target remains `not_reached`.**" in report
    assert "runs/46130992520" in report and "**31 seconds**" in report

    action = dict(line.split("=", 1) for line in (CAPTURE / "action-outputs.txt").read_text().splitlines())
    assert re.fullmatch("[0-9a-f]{40}", action["evidence_verifier_ref"])
    assert action["evidence_verifier_ref"] in report
    assert action["audit_exit_code"] == "0"
    assert "recorded audit exit was `0`" in report
    assert action["migration_execution_status"] == "not_requested"
    assert action["present"] == "false"  # Code-scanning opt-in, not SARIF file existence.
    check = load("artifact-check.json")
    assert VERIFY(CAPTURE) == check == {"status": "validated", "sarif_runs": 1, "sarif_results": 0}
    assert f"**{check['sarif_runs']} run and {check['sarif_results']} results**" in report

    pins = dict(re.findall(r"^\| `([^\x60]+)` \| `([0-9a-f]{64})` \| [0-9]+ \|$", report, re.M))
    assert set(pins) == set(ARTIFACTS)
    for name, digest in pins.items():
        data = (CAPTURE / name).read_bytes()
        assert hashlib.sha256(data).hexdigest() == digest
        assert f"| `{name}` | `{digest}` | {len(data)} |" in report
        assert b"/home/" not in data
