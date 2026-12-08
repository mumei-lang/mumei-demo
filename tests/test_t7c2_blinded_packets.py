"""Tests for T7 C2 blinded human-review packet generator and verdict scorer."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from scripts.t7c2_blinded_packets import (
    BLINDED_FORBIDDEN_KEYS,
    DEFAULT_COHORT,
    MIN_COHORT_SIZE,
    REQUIRED_CATEGORIES,
    SCHEMA_ANSWER_KEY,
    SCHEMA_MANIFEST,
    SCHEMA_PACKET,
    SCHEMA_SCORE_REPORT,
    SCHEMA_VERDICT_SHEET,
    build_blinded_bundle,
    score_reviewer_verdicts,
    write_blinded_bundle,
)


def _walk_keys(obj: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            keys.add(str(k))
            keys |= _walk_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            keys |= _walk_keys(item)
    return keys


def test_default_cohort_meets_preregistration_minimums() -> None:
    assert len(DEFAULT_COHORT) >= MIN_COHORT_SIZE
    categories = {c.category for c in DEFAULT_COHORT}
    assert set(REQUIRED_CATEGORIES).issubset(categories)


def test_blinded_packets_strip_all_ground_truth_and_spoilers() -> None:
    manifest, packets, answer_key, template = build_blinded_bundle()

    assert manifest["schema"] == SCHEMA_MANIFEST
    assert manifest["t7_c2_status"] == "not-measurable"
    assert manifest["cohort_size"] == len(DEFAULT_COHORT)
    assert answer_key["schema"] == SCHEMA_ANSWER_KEY
    assert template["schema"] == SCHEMA_VERDICT_SHEET
    assert template["not_packet_author_attestation"] is False

    # Packet ordering must be sorted by blinded packet_id (never grouped by category).
    ids = [p["packet_id"] for p in packets]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)

    for pkt in packets:
        assert pkt["schema"] == SCHEMA_PACKET
        found_keys = _walk_keys(pkt)
        assert not (found_keys & BLINDED_FORBIDDEN_KEYS)
        serialized_lower = json.dumps(pkt, ensure_ascii=False).lower()
        assert "# bug" not in serialized_lower
        assert "negative control" not in serialized_lower
        assert "expected_verdict" not in serialized_lower

    # Empty template contains no pre-filled verdicts.
    assert all(row["verdict"] == "" for row in template["verdicts"])
    assert all(row["duration_seconds"] is None for row in template["verdicts"])


def test_write_blinded_bundle_pins_exact_sha256_digests(tmp_path: Path) -> None:
    out_dir = tmp_path / "blinded"
    key_path = tmp_path / "private" / "answer_key.json"
    manifest = write_blinded_bundle(out_dir, answer_key_path=key_path)

    assert (out_dir / "packets_manifest.json").is_file()
    assert (out_dir / "verdict_sheet_template.json").is_file()
    assert key_path.is_file()
    assert not (out_dir / "answer_key_DO_NOT_SHARE_WITH_REVIEWERS.json").exists()

    actual_key_sha = hashlib.sha256(key_path.read_bytes()).hexdigest()
    assert manifest["answer_key_sha256"] == actual_key_sha

    for entry in manifest["packets"]:
        pkt_file = out_dir / entry["file"]
        assert pkt_file.is_file()
        assert hashlib.sha256(pkt_file.read_bytes()).hexdigest() == entry["sha256"]


def test_scorer_rejects_synthetic_reviewers_and_under_sized_cohorts() -> None:
    manifest, _packets, answer_key, _template = build_blinded_bundle()

    # Synthetic reviewer IDs must be rejected fail-closed.
    for fake_id in ("devin", "llm-reviewer", "claude_bot", "auto", "synthetic-1", ""):
        bad_sheet = {
            "schema": SCHEMA_VERDICT_SHEET,
            "reviewer_id": fake_id,
            "reviewer_is_independent_human": True,
            "not_packet_author_attestation": True,
            "verdicts": [
                {
                    "packet_id": e["packet_id"],
                    "verdict": e["expected_verdict"],
                    "duration_seconds": 45.0,
                    "rationale": "Checked contract diff.",
                }
                for e in answer_key["entries"]
            ],
        }
        report = score_reviewer_verdicts(
            manifest=manifest,
            answer_key=answer_key,
            verdict_sheets=[bad_sheet],
        )
        assert report["t7_c2_status"] == "not-measurable"
        assert report["reviewer_count"] == 0
        assert any("forbidden synthetic reviewer_id" in p for p in report["problems"])

    # Under-sized cohort (<10 packets) must stay not-measurable.
    partial_sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": e["packet_id"],
                "verdict": e["expected_verdict"],
                "duration_seconds": 30.0,
                "rationale": "Looks sound.",
            }
            for e in answer_key["entries"][:5]
        ],
    }
    partial_report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[partial_sheet],
    )
    assert partial_report["t7_c2_status"] == "not-measurable"
    assert any("minimum 10 required" in p for p in partial_report["problems"])


def test_scorer_computes_agreement_durations_and_cohens_kappa() -> None:
    manifest, _packets, answer_key, _template = build_blinded_bundle()

    entries = answer_key["entries"]
    sheet_a = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": e["packet_id"],
                "verdict": e["expected_verdict"],
                "duration_seconds": 40.0 + idx * 5.0,
                "rationale": "Verified precondition/postcondition boundary.",
            }
            for idx, e in enumerate(entries)
        ],
    }
    sheet_b = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-bob",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": e["packet_id"],
                "verdict": "needs_more_context" if idx == 0 else e["expected_verdict"],
                "duration_seconds": 50.0 + idx * 5.0,
                "rationale": "Checked contract and counterexample.",
            }
            for idx, e in enumerate(entries)
        ],
    }

    report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet_a, sheet_b],
    )
    assert report["schema"] == SCHEMA_SCORE_REPORT
    assert report["t7_c2_status"] == "measured"
    assert report["problems"] == []
    assert report["reviewer_count"] == 2
    assert report["scored_packet_count"] == len(entries)
    assert report["total_judgments"] == 2 * len(entries)
    assert report["overall_agreement_rate"] == round((2 * len(entries) - 1) / (2 * len(entries)), 4)
    assert report["needs_more_context_rate"] == round(1 / (2 * len(entries)), 4)
    assert report["duration_seconds"]["median"] is not None
    assert report["duration_seconds"]["p90"] >= report["duration_seconds"]["median"]
    assert len(report["inter_rater_agreement"]) == 1
    pair = report["inter_rater_agreement"][0]
    assert pair["shared_packets"] == len(entries)
    assert pair["raw_agreement"] == round((len(entries) - 1) / len(entries), 4)
    assert pair["cohens_kappa"] is not None and pair["cohens_kappa"] > 0.8


def test_cli_generate_and_score_roundtrip(tmp_path: Path) -> None:
    out_dir = tmp_path / "out"
    key_path = tmp_path / "key.json"
    score_out = tmp_path / "score.json"

    proc_gen = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "generate",
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(key_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_gen.returncode == 0, proc_gen.stderr
    assert "not-measurable" in proc_gen.stdout

    # Scoring the untouched empty template must stay not-measurable (zero synthetic verdicts).
    proc_score = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "score",
            "--manifest",
            str(out_dir / "packets_manifest.json"),
            "--answer-key",
            str(key_path),
            "--verdicts",
            str(out_dir / "verdict_sheet_template.json"),
            "--output",
            str(score_out),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_score.returncode == 0, proc_score.stderr
    score_data = json.loads(score_out.read_text(encoding="utf-8"))
    assert score_data["t7_c2_status"] == "not-measurable"
