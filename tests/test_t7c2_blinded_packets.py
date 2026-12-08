"""Tests for T7 C2 blinded human-review packet generator and verdict scorer."""

from __future__ import annotations

import dataclasses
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
    CohortCase,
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


def _z3_backed_external_cohort() -> tuple[CohortCase, ...]:
    """Clone DEFAULT_COHORT with real-shaped Z3 strength reports for external-cohort tests."""
    out: list[CohortCase] = []
    for c in DEFAULT_COHORT:
        out.append(
            dataclasses.replace(
                c,
                z3_strength_report={
                    "solver_engine": "z3",
                    "relation": c.strength_relation,
                    "weakening_detected": c.strength_relation in ("weakening", "incomparable"),
                    "vacuity_detected": c.strength_relation == "vacuous",
                    "before_requires_satisfiable": True,
                    "after_requires_satisfiable": c.strength_relation != "vacuous",
                },
            )
        )
    return tuple(out)


def test_default_cohort_meets_preregistration_minimums_and_non_bijective_classifications() -> None:
    assert len(DEFAULT_COHORT) >= MIN_COHORT_SIZE
    categories = {c.category for c in DEFAULT_COHORT}
    assert set(REQUIRED_CATEGORIES).issubset(categories)

    # failure_classification MUST NOT be a 1-to-1 predictor of expected_verdict.
    by_class: dict[str, set[str]] = {}
    for case in DEFAULT_COHORT:
        by_class.setdefault(case.failure_classification, set()).add(case.expected_verdict)
    assert any(len(verdicts) >= 2 for verdicts in by_class.values())


def test_blinded_packets_strip_all_ground_truth_and_spoilers() -> None:
    manifest, packets, answer_key, template = build_blinded_bundle()

    assert manifest["schema"] == SCHEMA_MANIFEST
    assert manifest["t7_c2_status"] == "not-measurable"
    assert manifest["rehearsal_only"] is True
    assert manifest["z3_strength_reports_verified"] is False
    assert manifest["cohort_size"] == len(DEFAULT_COHORT)
    assert answer_key["schema"] == SCHEMA_ANSWER_KEY
    assert answer_key["rehearsal_only"] is True
    assert template["schema"] == SCHEMA_VERDICT_SHEET
    assert template["not_packet_author_attestation"] is False

    ids = [p["packet_id"] for p in packets]
    assert ids == sorted(ids)
    assert len(set(ids)) == len(ids)

    for pkt in packets:
        assert pkt["schema"] == SCHEMA_PACKET
        assert pkt["strength_report"]["provenance"] == "rehearsal_handwritten"
        found_keys = _walk_keys(pkt)
        assert not (found_keys & BLINDED_FORBIDDEN_KEYS)
        serialized_lower = json.dumps(pkt, ensure_ascii=False).lower()
        assert "# bug" not in serialized_lower
        assert "negative control" not in serialized_lower
        assert "expected_verdict" not in serialized_lower

    assert all(row["verdict"] == "" for row in template["verdicts"])
    assert all(row["duration_seconds"] is None for row in template["verdicts"])


def test_builtin_rehearsal_cohort_cannot_become_measured() -> None:
    manifest, _packets, answer_key, _template = build_blinded_bundle()
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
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
        verdict_sheets=[sheet],
    )
    assert report["t7_c2_status"] == "not-measurable"
    assert any("rehearsal_only" in p for p in report["problems"])
    assert any("z3_strength_reports_verified" in p for p in report["problems"])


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
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )

    for fake_id in ("devin", "llm-reviewer", "claude_bot", "auto", "synthetic-1", "Devin 2", ""):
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


def test_scorer_supports_split_cohort_template_blanks_and_undefined_kappa() -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )
    entries = answer_key["entries"]
    expected_by_id = {e["packet_id"]: e["expected_verdict"] for e in entries}

    # Reviewer A fills the first half of template rows, leaving the second half untouched blank.
    rows_a = []
    rows_b = []
    mid = len(template["verdicts"]) // 2
    for idx, row in enumerate(template["verdicts"]):
        pid = row["packet_id"]
        if idx < mid:
            rows_a.append(
                {
                    **row,
                    "verdict": expected_by_id[pid],
                    "duration_seconds": 40.0,
                    "rationale": "Reviewed assigned first half.",
                }
            )
            rows_b.append(dict(row))
        else:
            rows_a.append(dict(row))
            rows_b.append(
                {
                    **row,
                    "verdict": expected_by_id[pid],
                    "duration_seconds": 55.0,
                    "rationale": "Reviewed assigned second half.",
                }
            )

    sheet_a = {
        **template,
        "reviewer_id": "human-alice",
        "not_packet_author_attestation": True,
        "verdicts": rows_a,
    }
    sheet_b = {
        **template,
        "reviewer_id": "human-bob",
        "not_packet_author_attestation": True,
        "verdicts": rows_b,
    }

    split_report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet_a, sheet_b],
    )
    assert split_report["t7_c2_status"] == "measured"
    assert split_report["reviewer_count"] == 2
    assert split_report["scored_packet_count"] == len(entries)
    assert split_report["overall_agreement_rate"] == 1.0
    assert len(split_report["digest_pins"]["manifest_sha256"]) == 64
    assert len(split_report["digest_pins"]["verdict_sheets"]) == 2

    # When two raters output a single identical label on all shared packets,
    # Cohen's kappa denominator (1 - p_e) is 0 -> must return None, NOT 1.0.
    const_a = {
        **template,
        "reviewer_id": "human-carol",
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                **row,
                "verdict": "approve_spec_change",
                "duration_seconds": 30.0,
                "rationale": "Constant label test.",
            }
            for row in template["verdicts"]
        ],
    }
    const_b = {
        **template,
        "reviewer_id": "human-dave",
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                **row,
                "verdict": "approve_spec_change",
                "duration_seconds": 35.0,
                "rationale": "Constant label test.",
            }
            for row in template["verdicts"]
        ],
    }
    const_report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[const_a, const_b],
    )
    assert const_report["inter_rater_agreement"][0]["raw_agreement"] == 1.0
    assert const_report["inter_rater_agreement"][0]["cohens_kappa"] is None


def test_scorer_computes_agreement_durations_and_cohens_kappa() -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )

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


def test_cli_generate_external_cohort_and_score_roundtrip(tmp_path: Path) -> None:
    cohort_file = tmp_path / "private_cohort.json"
    cohort_file.write_text(
        json.dumps([dataclasses.asdict(c) for c in _z3_backed_external_cohort()], indent=2),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    key_path = tmp_path / "key.json"
    score_out = tmp_path / "score.json"

    proc_gen = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "generate",
            "--cohort-file",
            str(cohort_file),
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
    assert "rehearsal_only=False" in proc_gen.stdout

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
    assert score_data["digest_pins"]["manifest_sha256"] == hashlib.sha256(
        (out_dir / "packets_manifest.json").read_bytes()
    ).hexdigest()


def test_invalid_expected_verdict_or_category_fails_closed(tmp_path: Path) -> None:
    bad_cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]
    bad_cases[0]["expected_verdict"] = "approve_spec_chagne"
    bad_file = tmp_path / "typo_cohort.json"
    bad_file.write_text(json.dumps(bad_cases, indent=2), encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "generate",
            "--cohort-file",
            str(bad_file),
            "--out-dir",
            str(tmp_path / "out"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "invalid expected_verdict" in proc.stderr

    # Null category must be rejected rather than coerced to "None".
    null_cat_cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]
    null_cat_cases[0]["category"] = None
    null_cat_file = tmp_path / "null_cat_cohort.json"
    null_cat_file.write_text(json.dumps(null_cat_cases, indent=2), encoding="utf-8")
    proc_null = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "generate",
            "--cohort-file",
            str(null_cat_file),
            "--out-dir",
            str(tmp_path / "out_null"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_null.returncode == 1
    assert "non-empty string category" in proc_null.stderr

    # Also fail closed in score_reviewer_verdicts if an answer_key entry has a typo.
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )
    answer_key["entries"][0]["expected_verdict"] = "approve_spec_chagne"
    manifest["answer_key_sha256"] = hashlib.sha256(
        (json.dumps(answer_key, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    ).hexdigest()
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": e["packet_id"],
                "verdict": "approve_spec_change",
                "duration_seconds": 30.0,
                "rationale": "Checked.",
            }
            for e in answer_key["entries"]
        ],
    }
    report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet],
    )
    assert report["t7_c2_status"] == "not-measurable"
    assert any("invalid expected_verdict" in p for p in report["problems"])


def test_additional_category_beyond_required_three_is_allowed() -> None:
    base = list(_z3_backed_external_cohort())
    extra = dataclasses.replace(
        base[0],
        case_key="mb_01_migration_backlog_p6",
        category="migration_decision_backlog",
    )
    cohort = tuple(base + [extra])
    manifest, _packets, answer_key, _template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": e["packet_id"],
                "verdict": e["expected_verdict"],
                "duration_seconds": 35.0,
                "rationale": "Checked.",
            }
            for e in answer_key["entries"]
        ],
    }
    report = score_reviewer_verdicts(
        manifest=manifest,
        answer_key=answer_key,
        verdict_sheets=[sheet],
    )
    assert report["t7_c2_status"] == "measured"
    assert "migration_decision_backlog" in report["per_category"]
    assert report["per_category"]["migration_decision_backlog"]["total"] == 1


