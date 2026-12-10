"""Fail-closed verification of real-decision application raw-artifact digest pins."""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
ANALYSIS_DIR = REPO_ROOT / "docs" / "analysis"
PROOF_ROOT = REPO_ROOT / "proofs" / "human-decision-application"
REMEDIATION_HEADING = "## 2026-12-10 digest-pin remediation"

REMEDIATED_REPORTS = {
    "2026-12-04-real-decision-application-easter3-r2.md": "easter3-r2",
    "2026-12-04-real-decision-application-payment-ledger-l2.md": "payment-ledger-l2",
    "2026-12-04-real-decision-application-payment-ledger-p1.md": "payment-ledger-p1",
    "2026-12-04-real-decision-application-ymd2ord-r11.md": "ymd2ord-r11",
    "2026-12-05-real-decision-application-payment-ledger-l6.md": "payment-ledger-l6",
    "2026-12-05-real-decision-application-payment-ledger-p6.md": "payment-ledger-p6",
    "2026-12-05-real-decision-application-payment-ledger-p7.md": "payment-ledger-p7",
}

REQUIRED_ARTIFACTS = (
    "application.json",
    "external-event.retrieval-recorded.json",
    "requirements.after.json",
)
CONSUMED_PACKET_ARTIFACTS = (
    "decision-packet.consumed.json",
    "decision-packet.consumed.md",
)
PIN_ROW_RE = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| (\d+) \|$", re.MULTILINE)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _remediation_section(report_name: str) -> str:
    text = (ANALYSIS_DIR / report_name).read_text(encoding="utf-8")
    assert text.count(REMEDIATION_HEADING) == 1
    section = text.split(REMEDIATION_HEADING, 1)[1]
    return section.split("\n## ", 1)[0]


def _pin_rows(report_name: str) -> dict[str, tuple[str, int]]:
    rows = {}
    for path_text, sha256, byte_length in PIN_ROW_RE.findall(_remediation_section(report_name)):
        assert path_text not in rows
        rows[path_text] = (sha256, int(byte_length))
    assert rows
    return rows


def _expected_artifact_paths(row: str) -> set[str]:
    row_dir = PROOF_ROOT / row
    names = list(REQUIRED_ARTIFACTS)
    consumed_present = [(row_dir / name).exists() for name in CONSUMED_PACKET_ARTIFACTS]
    assert consumed_present == [False, False] or consumed_present == [True, True]
    if all(consumed_present):
        names.extend(CONSUMED_PACKET_ARTIFACTS)
    return {f"proofs/human-decision-application/{row}/{name}" for name in names}


def test_every_real_decision_application_report_has_dedicated_digest_pin_section() -> None:
    reports = sorted(ANALYSIS_DIR.glob("2026-12-0*-real-decision-application-*.md"))
    assert reports
    for report in reports:
        text = report.read_text(encoding="utf-8")
        assert re.search(r"^##\s+(?:\d+\.\s+)?Digest Pins\b", text, re.MULTILINE) or (
            REMEDIATION_HEADING in text
        ), report.name


def test_remediation_sections_cover_exactly_the_row_raw_artifacts() -> None:
    for report_name, row in REMEDIATED_REPORTS.items():
        rows = _pin_rows(report_name)
        assert set(rows) == _expected_artifact_paths(row)
        for path_text in rows:
            assert path_text.startswith(f"proofs/human-decision-application/{row}/")
            assert ".." not in Path(path_text).parts


def test_remediation_digests_and_byte_lengths_match_raw_artifact_bytes() -> None:
    for report_name in REMEDIATED_REPORTS:
        for path_text, (expected_sha256, expected_byte_length) in _pin_rows(report_name).items():
            artifact = REPO_ROOT / path_text
            assert artifact.is_file(), path_text
            artifact_bytes = artifact.read_bytes()
            assert len(artifact_bytes) == expected_byte_length, path_text
            assert hashlib.sha256(artifact_bytes).hexdigest() == expected_sha256, path_text
