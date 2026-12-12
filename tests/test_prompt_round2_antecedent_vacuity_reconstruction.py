"""Fail-closed checks for the round-2 antecedent-vacuity evidence remediation."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
EVIDENCE_ROOT = REPO_ROOT / "docs" / "analysis" / "evidence"
RECONSTRUCTION_ROOT = EVIDENCE_ROOT / "prompt-round2-antecedent-vacuity-reconstruction"
REMEDIATION_REPORT = REPO_ROOT / "docs" / "analysis" / "2026-12-10-prompt-round2-antecedent-vacuity-evidence-remediation.md"
MANIFEST_PATH = RECONSTRUCTION_ROOT / "reconstruction-manifest.json"
PIN_ROW_RE = re.compile(r"^\| `([^`]+)` \| `([0-9a-f]{64})` \| (\d+) \|$", re.MULTILINE)
EXPECTED_COUNTS = {
    (1, "A"): (3, 21, 13),
    (1, "B"): (4, 16, 3),
    (2, "A"): (4, 17, 4),
    (2, "B"): (2, 10, 5),
    (3, "A"): (3, 11, 4),
    (3, "B"): (2, 12, 1),
    (4, "A"): (5, 15, 7),
    (4, "B"): (3, 11, 10),
    (5, "A"): (3, 15, 6),
    (5, "B"): (5, 12, 3),
}


def _reject_constant(value: str):
    raise ValueError(f"non-standard JSON constant {value}")


def _object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON object key {key!r}")
        out[key] = value
    return out


def strict_json(path: Path):
    return json.loads(
        path.read_bytes().decode("utf-8"),
        object_pairs_hook=_object_without_duplicate_keys,
        parse_constant=_reject_constant,
    )


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def pin(path: Path) -> tuple[str, int]:
    data = path.read_bytes()
    return sha256_bytes(data), len(data)


def input_path(round_number: int, arm: str) -> Path:
    return EVIDENCE_ROOT / "multiround-round2" / f"round{round_number}-arm{arm}.json"


def report_path(round_number: int, arm: str) -> Path:
    return RECONSTRUCTION_ROOT / f"round{round_number}-arm{arm}.negative-domain-mutation-reconstruction.json"


def rel(path: Path) -> str:
    return path.relative_to(REPO_ROOT).as_posix()


def antecedent_counts(report: dict) -> tuple[int, int, int]:
    counts = {"survived": 0, "killed": 0, "invalid": 0}
    for case in report.get("cases") or []:
        for row in case.get("rows") or []:
            if row.get("op") == "antecedent-vacuity":
                outcome = row.get("outcome")
                assert outcome in counts
                counts[outcome] += 1
    return counts["survived"], counts["killed"], counts["invalid"]


def test_historical_armb_reports_are_replication_evidence_not_round2_evidence() -> None:
    assert sorted(EVIDENCE_ROOT.glob("antecedent-vacuity-validation-round*-armA.json")) == []
    historical_counts = {}
    for round_number in range(1, 6):
        historical_path = EVIDENCE_ROOT / f"antecedent-vacuity-validation-round{round_number}-armB.json"
        assert historical_path.is_file()
        historical = strict_json(historical_path)
        replication_input = EVIDENCE_ROOT / "multiround-replication" / f"round{round_number}-armB.json"
        round2_input = EVIDENCE_ROOT / "multiround-round2" / f"round{round_number}-armB.json"
        assert historical["benchmark_digest"] == sha256_bytes(replication_input.read_bytes())
        assert historical["benchmark_digest"] != sha256_bytes(round2_input.read_bytes())
        historical_counts[round_number] = antecedent_counts(historical)[:2]

    round2_table_armb = {1: (3, 13), 2: (2, 9), 3: (2, 12), 4: (3, 10), 5: (4, 9)}
    assert historical_counts == {1: (3, 12), 2: (2, 18), 3: (7, 21), 4: (6, 15), 5: (6, 10)}
    assert all(historical_counts[r] != round2_table_armb[r] for r in range(1, 6))


def test_manifest_binds_every_input_output_and_execution_record() -> None:
    manifest = strict_json(MANIFEST_PATH)
    assert manifest["schema"] == "mumei-demo.prompt-round2-antecedent-vacuity-reconstruction-manifest/v0"
    assert manifest["post_hoc_reconstruction"] is True
    assert manifest["llm_invocations"] == 0
    assert manifest["mumei_demo_execution_commit"] == "14ab9237e957c95cabdf7c1fa2f2cb7a1fdb2272"
    assert manifest["mumei_demo_tracked_dirty_at_start"] is False
    # two distinct exact pins, never conflated:
    #
    # (i) the historical measurement pin — the script bytes as they were when
    # the recorded measurement executed at commit 14ab9237. These bytes are
    # immutable historical evidence; the manifest records them exactly and the
    # test pins them exactly (never regex-format-only):
    assert manifest["measurement_script"]["sha256"] == "abe686e76780524907275f500ec89aa2199153645d929eb26300e99254774296"
    assert manifest["measurement_script"]["bytes"] == 24705
    # (ii) the sanctioned current containment-migration pin — the live script
    # revision after the W5d1 containment migration, a reviewed containment-only
    # revision whose measurement output byte-equivalence is pinned in
    # tests/test_w5d_regenerable_output_containment.py. The live file is never
    # compared against the historical manifest bytes; it is bound exactly
    # (sha256, not size-only) so that any future script byte drift — even one
    # byte — fails this test again:
    current_script = (REPO_ROOT / manifest["measurement_script"]["path"]).read_bytes()
    assert hashlib.sha256(current_script).hexdigest() == "df25fae637097f5f1abcf2952c8985bd96142341b2804388d2d0a096fad0709c"
    assert len(current_script) == 24774
    # (iii) the two pins must never collapse into one: the migration revision
    # is distinct from the measured historical bytes
    assert manifest["measurement_script"]["sha256"] != hashlib.sha256(current_script).hexdigest()

    verifier = manifest["verifier"]
    assert verifier["version_output"] == "mumei 0.7.4"
    assert verifier["sha256"] == "c76e8d084c3c79c7451c8ceeafc85ebf1b20c866240d7ae59a9f2355790dd679"
    assert verifier["bytes"] == 335029616
    assert verifier["source_repo_commit"] == "bb5f58c9e7cdf3ac6b56a66ead2d0060d2d6f3ec"
    assert verifier["z3"]["version"] == "4.14.1.0"
    assert verifier["z3"]["sha256"] == "a39c876972b15a059ebe005885e7cc419951cf17ce41a615585ce097cc2c1aa4"
    assert verifier["z3"]["bytes"] == 34519280

    corpus = manifest["reference_corpus"]
    assert corpus["case_count"] == 71
    assert corpus["corpus_sha256"] == "a6454f5f430e8c0e4902038e9dc4c5c30e2a896e4144a8b1225e8dbec8415737"
    assert len(corpus["cases"]) == 71
    assert len({case["id"] for case in corpus["cases"]}) == 71
    assert all(len(case["case_hash"]) == len(case["source_hash"]) == 64 for case in corpus["cases"])

    corpus_bytes = json.dumps(corpus["cases"], sort_keys=True, separators=(",", ":")).encode()
    assert sha256_bytes(corpus_bytes) == corpus["corpus_sha256"]

    runs = manifest["runs"]
    assert {(run["round"], run["arm"]) for run in runs} == set(EXPECTED_COUNTS)
    assert len(runs) == 10
    for run in runs:
        round_number = run["round"]
        arm = run["arm"]
        assert run["returncode"] == 0
        assert run["input"]["path"] == rel(input_path(round_number, arm))
        assert (run["input"]["sha256"], run["input"]["bytes"]) == pin(input_path(round_number, arm))
        assert run["output"]["path"] == rel(report_path(round_number, arm))
        assert (run["output"]["sha256"], run["output"]["bytes"]) == pin(report_path(round_number, arm))
        assert (run["stdout_sha256"], run["stdout_bytes"]) == pin(report_path(round_number, arm))
        assert run["stderr"] == {
            "sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
            "bytes": 0,
            "path": None,
        }

        report = strict_json(report_path(round_number, arm))
        assert report["schema"] == "mumei-demo.negative-domain-mutation-sensitivity/v0"
        assert report["status"] == "measured"
        assert report["report_only"] is True
        assert report["benchmark_digest"] == run["input"]["sha256"]
        assert report["limits"]["verify_timeout_seconds"] == 30
        assert report["limits"]["max_mutants_per_case"] == 24
        assert "antecedent-vacuity" in report["operators"]


def test_remediation_digest_pin_section_covers_exactly_the_evidence_bytes() -> None:
    text = REMEDIATION_REPORT.read_text(encoding="utf-8")
    assert text.count("## Digest pins") == 1
    section = text.split("## Digest pins", 1)[1]
    rows = {}
    for path_text, sha256, byte_length in PIN_ROW_RE.findall(section):
        assert path_text not in rows
        rows[path_text] = (sha256, int(byte_length))

    expected = {
        rel(input_path(round_number, arm))
        for round_number in range(1, 6)
        for arm in "AB"
    }
    expected.update(
        rel(report_path(round_number, arm))
        for round_number in range(1, 6)
        for arm in "AB"
    )
    expected.add(rel(MANIFEST_PATH))
    assert set(rows) == expected
    assert len(rows) == 21

    for path_text, (expected_sha256, expected_bytes) in rows.items():
        artifact = REPO_ROOT / path_text
        assert artifact.is_file(), path_text
        assert pin(artifact) == (expected_sha256, expected_bytes), path_text


def test_reconstructed_counts_match_committed_report_bytes() -> None:
    totals = {"A": [0, 0, 0], "B": [0, 0, 0]}
    for (round_number, arm), expected in EXPECTED_COUNTS.items():
        counts = antecedent_counts(strict_json(report_path(round_number, arm)))
        assert counts == expected
        for index, value in enumerate(counts):
            totals[arm][index] += value
    assert totals == {"A": [18, 79, 34], "B": [16, 61, 22]}


def test_remediation_report_states_post_hoc_boundary_and_no_overwrite_relationship() -> None:
    text = REMEDIATION_REPORT.read_text(encoding="utf-8")
    assert "post-hoc evidence-hygiene audit and offline reconstruction" in text
    assert "not the original round-2 measurement" in text
    assert "does not rewrite the historical" in text
    assert "No LLM was called" in text
    assert "preserved unchanged" in text
    assert "contract-sensitivity evidence only" in text
    assert "no stderr artifact files exist" in text
