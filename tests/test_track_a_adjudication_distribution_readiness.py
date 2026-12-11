"""Fail-closed checks for the Track A adjudication distribution readiness report."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-11-track-a-adjudication-distribution-readiness.md"
CORPUS = REPO_ROOT / "proofs" / "oss_audit_track_a_v075_post1728" / "corpus_manifest.json"
PIN_ROW_RE = re.compile(r"^\| `?([^|`]+?)`? \| (\d+) \| `([0-9a-f]{64})` \|$", re.MULTILINE)

EXPECTED_GENERATED_PINS = {
    "reviewer distribution zip (track-a-reviewer-distribution.zip)": (
        532979,
        "6a48b7b3a4321d52be4e67edd837afd66737219d751829c9a77946f2d001b5bf",
    ),
    "reviewer distribution package report": (
        8891,
        "9fbf061a83d7f31c6c5d4d48b6dde79aea6c204da93c81d65dc4cc0150940bbf",
    ),
    "private digest inventory": (
        987,
        "80da5477d189d1efa2978d1989670a87a1d236aeefde23ea254d29d14ba8bd21",
    ),
    "coordinator manifest": (
        14800,
        "1c999d7c010e9194250f8e64c956be46faef0b7dd00def5bb15a7c1384eed8c9",
    ),
    "coordinator answer key": (
        23920,
        "073354b6c144cf551b62c4b527688f13e3a0047123f4281c0d9541790a507486",
    ),
    "empty blinded-verdict template zip member": (
        5863,
        "0c6fc8d7fff94a5c80c5ba00cfe0ee545f377dff935cae0f50c3155864965fd8",
    ),
}

PUBLIC_INPUTS = {
    "proofs/oss_audit_track_a_v075_post1728/corpus_manifest.json",
    "proofs/oss_audit_track_a_v075_post1728/triage_verdicts.json",
    "proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.audit.json",
    "proofs/oss_audit_track_a_v075_post1728/go_retryablehttp.sarif.json",
    "proofs/oss_audit_track_a_v075_post1728/urllib3_util.audit.json",
    "proofs/oss_audit_track_a_v075_post1728/urllib3_util.sarif.json",
    "proofs/oss_audit_track_a_v075_post1728/semver_src.audit.json",
    "proofs/oss_audit_track_a_v075_post1728/semver_src.sarif.json",
    "proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.audit.json",
    "proofs/oss_audit_track_a_v075_post1728/openzeppelin_math.sarif.json",
    "proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.audit.json",
    "proofs/oss_audit_track_a_v075_post1728/openzeppelin_erc20.sarif.json",
}

TOOLING_INPUTS = {
    "scripts/track_a_adjudication.py",
    "scripts/package_blinded_reviewer_distribution.py",
    "docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md",
}

EXPECTED_TOOLING_PINS = {
    "scripts/track_a_adjudication.py": (
        55220,
        "9f9c71e1fc6e2f9f4c394ebb8b64c077787b575350bf98b4547177a913f5d42d",
    ),
    "scripts/package_blinded_reviewer_distribution.py": (
        48499,
        "03a31a90d8c650af2a2d44a39bd26bf21b4a4e745b75d14c6f6c1f1d3724cc6a",
    ),
    "docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md": (
        14665,
        "6bf28ce5174a5fb2396dc85da7ae5cc227d317a94beaa1f41d7e1f7084c604c8",
    ),
}

EXPECTED_UPSTREAM_COMMITS = {
    "hashicorp/go-retryablehttp": "7e8e6f42169e7dc20bf5af008698a6a06997b6e4",
    "urllib3/urllib3": "90afd7d87cb348c16094cc24493971324be928a0",
    "dtolnay/semver": "280ebcb6edac3aa4cdc545dbff8a26c5ac4861fe",
    "OpenZeppelin/openzeppelin-contracts": "22300bec6ae0c8d514f7728afb3fd3a0e381e668",
}


def report_text() -> str:
    return REPORT.read_text(encoding="utf-8")


def digest_section() -> str:
    text = report_text()
    assert text.count("## 5. Digest Pins") == 1
    return text.split("## 5. Digest Pins", 1)[1]


def subsection(title: str) -> str:
    section = digest_section()
    assert section.count(title) == 1
    tail = section.split(title, 1)[1]
    return tail.split("\n### ", 1)[0]


def pin_rows(section: str) -> dict[str, tuple[int, str]]:
    rows: dict[str, tuple[int, str]] = {}
    for artifact, byte_count, sha256 in PIN_ROW_RE.findall(section):
        assert artifact not in rows
        rows[artifact] = (int(byte_count), sha256)
    assert rows
    return rows


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_readiness_report_exists_and_has_dedicated_digest_pin_section() -> None:
    assert REPORT.is_file()
    text = report_text()
    assert "## 5. Digest Pins" in text
    assert "### 5.1 Generated private materials (digest-only public pins)" in text
    assert "### 5.2 Public pinned cohort inputs" in text
    assert "### 5.3 Tooling and protocol inputs" in text


def test_generated_private_material_digest_pins_are_exact() -> None:
    rows = pin_rows(subsection("### 5.1 Generated private materials"))
    assert rows == EXPECTED_GENERATED_PINS


def test_public_cohort_input_pins_recompute_from_committed_bytes() -> None:
    rows = pin_rows(subsection("### 5.2 Public pinned cohort inputs"))
    assert set(rows) == PUBLIC_INPUTS
    for path_text, (byte_count, sha256) in rows.items():
        artifact = REPO_ROOT / path_text
        assert artifact.is_file(), path_text
        raw = artifact.read_bytes()
        assert len(raw) == byte_count, path_text
        assert hashlib.sha256(raw).hexdigest() == sha256, path_text


def test_tooling_and_protocol_pins_are_fixed_historical_context() -> None:
    rows = pin_rows(subsection("### 5.3 Tooling and protocol inputs"))
    assert rows == EXPECTED_TOOLING_PINS
    assert set(rows) == TOOLING_INPUTS


def test_upstream_commit_table_matches_pinned_corpus_manifest() -> None:
    text = report_text()
    manifest = json.loads(CORPUS.read_text(encoding="utf-8"))
    commits_by_repo: dict[str, set[str]] = {}
    for run in manifest["runs"]:
        commits_by_repo.setdefault(run["repo"], set()).add(run["commit_sha"])
    assert all(len(commits) == 1 for commits in commits_by_repo.values())
    manifest_commits = {repo: next(iter(commits)) for repo, commits in commits_by_repo.items()}
    assert manifest_commits == EXPECTED_UPSTREAM_COMMITS
    for repo, commit in EXPECTED_UPSTREAM_COMMITS.items():
        assert f"| `{repo}` | `{commit}` |" in text


def test_operational_counts_and_validation_rows_are_exact() -> None:
    text = report_text()
    for required in (
        "**29 blinded file-review packets**",
        "**30 zip members**",
        "**19 rows**",
        "`status=generated`",
        "`review_units=29`",
        "`machine_positive_rows=19`",
        "`status=validated`",
        "`file_count=30`",
        "`zip_bytes=532979`",
    ):
        assert required in text
    validation_section = text.split("## 3. Validation outcome", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in validation_section.splitlines() if line.startswith("| ") and line.endswith("`passed` |")]
    assert len(rows) == 6
    assert {row.split("|")[1].strip() for row in rows} == {
        "strict JSON parse",
        "closed-world schema and key scan",
        "input tree closed-layout scan",
        "private-string leakage scan",
        "symlink, path-traversal, and absolute-path policy",
        "empty human-judgment template",
    }


def test_report_preserves_human_evidence_boundary() -> None:
    text = report_text()
    for required in (
        "human adjudication remains **not-measurable**",
        "No human review has been performed.",
        "T7 C2 remains\n`not-measurable`",
        "does **not** measure detector accuracy",
        "never satisfy the\nhuman-adjudication gate",
        "real independent human review",
        "private random salt",
        "not a public\nreconstruction procedure",
        "producer-side\noperational evidence with digest pinning",
        "not consumer-independent inspection",
    ):
        assert required in text
    assert "status: measured" not in text.lower()
    assert "human-attested" not in text.lower()


def test_report_does_not_embed_private_material_or_local_paths() -> None:
    text = report_text()
    assert "/home/" not in text
    assert "/tmp/" not in text
    assert "sk-or-" not in text
    assert "`--salt`" not in text
    assert re.search(r"[0-9a-f]{64}\.json", text) is None
    assert "coordinator/manifest.json" not in text
    assert "coordinator/answer-key.json" not in text
    for forbidden in (
        "confirmed_defect",
        "not_a_defect",
        "machine_detected",
        "machine_missed",
        "producer triage verdict",
    ):
        assert forbidden not in text
