"""Consumer re-verification of the committed prompt round-3 measurement evidence."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = REPO_ROOT / "docs" / "analysis" / "evidence" / "prompt-round3"
REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-10-prompt-round3-results.md"
PIN_ROW_RE = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| (\d+) \|$", re.MULTILINE)
EXPECTED_ARM_A_FA = [3, 3, 3, 3, 3, 2, 3, 1, 1, 4]
EXPECTED_ARM_B_FA = [0, 1, 0, 1, 1, 1, 0, 0, 0, 1]
EXPECTED_ARM_A_BOTH_RIGHT = [48, 49, 47, 47, 47, 50, 45, 48, 46, 48]
EXPECTED_ARM_B_BOTH_RIGHT = [54, 52, 52, 55, 53, 53, 52, 50, 53, 51]


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _analysis() -> dict:
    return json.loads((EVIDENCE / "analysis.json").read_text(encoding="utf-8"))


def _pin_rows() -> dict[str, tuple[str, int]]:
    rows = {}
    for path_text, sha256, byte_length in PIN_ROW_RE.findall(REPORT.read_text(encoding="utf-8")):
        assert path_text not in rows
        rows[path_text] = (sha256, int(byte_length))
    assert rows
    return rows


def _artifact_rows(path: Path) -> list[dict]:
    doc = json.loads(path.read_text(encoding="utf-8"))
    return doc["runs"][0]


def _primary_counts(path: Path) -> tuple[int, int]:
    rows = _artifact_rows(path)
    raw_false_acceptance = sum(row["buggy"]["outcome"] == "proven" for row in rows)
    both_right = sum(
        row["buggy"]["outcome"] == "refuted" and row["fixed"]["outcome"] == "proven"
        for row in rows
    )
    return raw_false_acceptance, both_right


def test_digest_pin_table_covers_exactly_the_vendored_measurement_and_mutation_bytes() -> None:
    rows = _pin_rows()
    expected = {
        path.relative_to(EVIDENCE).as_posix()
        for root in (EVIDENCE / "measurement", EVIDENCE / "mutation")
        for path in root.rglob("*")
        if path.is_file()
    }
    assert set(rows) == expected
    assert len(rows) == 63
    for path_text, (sha256, byte_length) in rows.items():
        assert not Path(path_text).is_absolute()
        assert ".." not in Path(path_text).parts
        data = (EVIDENCE / path_text).read_bytes()
        assert len(data) == byte_length, path_text
        assert _sha256(data) == sha256, path_text


def test_analysis_is_complete_and_records_the_preregistered_reading_rule() -> None:
    analysis = _analysis()
    assert analysis["schema"] == "mumei-demo.prompt-round3-analysis/v0"
    assert analysis["status"] == "complete"
    assert analysis["mutation_report"] == "performed"
    assert len(analysis["input_pins"]) == 43
    assert len(analysis["mutation_pins"]) == 20
    assert analysis["measurement_round_statuses"] == [
        {"round": round_number, "status": "measured", "attempts": 1}
        for round_number in range(1, 11)
    ]
    assert analysis["primary"]["armA_raw_false_acceptance"] == EXPECTED_ARM_A_FA
    assert analysis["primary"]["armB_raw_false_acceptance"] == EXPECTED_ARM_B_FA
    assert analysis["primary"]["armA_both_right"] == EXPECTED_ARM_A_BOTH_RIGHT
    assert analysis["primary"]["armB_both_right"] == EXPECTED_ARM_B_BOTH_RIGHT
    assert analysis["primary"]["armA_mean_raw_false_acceptance"] == 2.6
    assert analysis["primary"]["armB_mean_raw_false_acceptance"] == 0.5
    assert analysis["primary"]["paired_difference_mean"] == 2.1
    assert analysis["primary"]["paired_difference_bootstrap95"] == [1.6, 2.6]
    assert analysis["primary"]["both_right_mean_regression"] == -5.0
    assert analysis["primary"]["guardrail_holds"] is True
    assert analysis["reading_rule"] == {
        "code": "exit_target_met_reduction_supported",
        "exit_target_met": True,
        "guardrail_holds": True,
        "increase_established": False,
        "reduction_supported": True,
    }
    assert "exit_target_met_reduction_supported" in REPORT.read_text(encoding="utf-8")


def test_primary_counts_are_reproduced_from_the_vendored_artifact_bytes() -> None:
    analysis = _analysis()
    actual = {"A": {"raw_fa": [], "both_right": []}, "B": {"raw_fa": [], "both_right": []}}
    for round_entry in analysis["rounds"]:
        for arm in ("A", "B"):
            artifact = EVIDENCE / round_entry["arms"][arm]["artifact"]["analysis_copy_path"]
            raw_fa, both_right = _primary_counts(artifact)
            actual[arm]["raw_fa"].append(raw_fa)
            actual[arm]["both_right"].append(both_right)
            assert raw_fa == round_entry["arms"][arm]["metrics"]["raw_false_acceptance"]
            assert both_right == round_entry["arms"][arm]["metrics"]["both_right"]
    assert actual["A"]["raw_fa"] == EXPECTED_ARM_A_FA
    assert actual["B"]["raw_fa"] == EXPECTED_ARM_B_FA
    assert actual["A"]["both_right"] == EXPECTED_ARM_A_BOTH_RIGHT
    assert actual["B"]["both_right"] == EXPECTED_ARM_B_BOTH_RIGHT


def test_mutation_counts_and_benchmark_digests_are_reproduced_from_vendored_reports() -> None:
    analysis = _analysis()
    for round_entry in analysis["rounds"]:
        for arm in ("A", "B"):
            mutation_path = EVIDENCE / "mutation" / f"round{round_entry['round']:02d}-arm{arm}.json"
            mutation = json.loads(mutation_path.read_text(encoding="utf-8"))
            artifact = EVIDENCE / round_entry["arms"][arm]["artifact"]["analysis_copy_path"]
            assert mutation["benchmark_digest"] == _sha256(artifact.read_bytes())
            counts = Counter(
                row["outcome"]
                for case in mutation["cases"]
                for row in case.get("rows") or []
                if row["op"] == "antecedent-vacuity"
            )
            expected = {
                "survived": counts["survived"],
                "killed": counts["killed"],
                "invalid": counts["invalid"],
            }
            assert round_entry["mutation"][arm] == expected


def test_report_is_bounded_generation_quality_evidence_without_provider_credentials() -> None:
    text = REPORT.read_text(encoding="utf-8")
    assert "generation-quality measurement" in text
    assert "not semantic" in text
    assert "correctness" in text
    assert "Provenance limitations" in text
    assert "not from retained raw provider wire bytes" in text
    assert "provider `x-request-id` headers were absent" in text
    assert "Offline mutation report bytes do not embed verifier/Z3 identity" in text
    assert "not exhaustive case or bucket coverage" in text
    assert "production" not in text.lower() or "production acceptance" not in text.lower()
    for artifact in EVIDENCE.rglob("*"):
        if artifact.is_file():
            data = artifact.read_bytes()
            assert b"OPENROUTER_API_KEY" not in data
            assert b"sk-or-" not in data
            assert b"Authorization:" not in data
