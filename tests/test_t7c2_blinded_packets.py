"""Tests for T7 C2 blinded human-review packet generator and verdict scorer."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.t7c2_blinded_packets as t7
from scripts.t7c2_blinded_packets import (
    BLINDED_FORBIDDEN_KEYS,
    DEFAULT_COHORT,
    MIN_COHORT_SIZE,
    REQUIRED_CATEGORIES,
    SCHEMA_ANSWER_KEY,
    SCHEMA_BUILT_COHORT,
    SCHEMA_COHORT_SEED,
    SCHEMA_MANIFEST,
    SCHEMA_PACKET,
    SCHEMA_SCORE_REPORT,
    SCHEMA_VERDICT_SHEET,
    CohortCase,
    build_blinded_bundle,
    build_cohort_from_seed,
    load_cohort_seed,
    parse_external_cohort,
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
        # The rehearsal fixture historically used relation label "vacuous";
        # mumei-agent.spec-strength/v1 represents that as relation=weakening
        # plus vacuity_detected=true.
        relation = "weakening" if c.strength_relation == "vacuous" else c.strength_relation
        vacuous = c.strength_relation == "vacuous"
        out.append(
            dataclasses.replace(
                c,
                strength_relation=relation,
                z3_strength_report={
                    "solver_engine": "z3",
                    "z3_version": "5.4.1-test",
                    "comparison_schema": "mumei-agent.spec-strength/v1",
                    "relation": relation,
                    "weakening_detected": relation in ("weakening", "incomparable"),
                    "vacuity_detected": vacuous,
                    "before_requires_satisfiable": True,
                    "after_requires_satisfiable": not vacuous,
                    "contract_satisfiable": not vacuous,
                    "before_spec_sha256": hashlib.sha256(c.before_contract.encode()).hexdigest(),
                    "after_spec_sha256": hashlib.sha256(c.after_contract.encode()).hexdigest(),
                    "raw_report_sha256": hashlib.sha256((c.case_key + ":raw").encode()).hexdigest(),
                    "reasons": ["unit-test Z3-shaped fixture"],
                    "checks": {
                        "after_requires_satisfiable": not vacuous,
                        "after_contract_satisfiable": not vacuous,
                        "after_contract_realizable": not vacuous,
                        "before_requires_satisfiable": True,
                        "before_ensures_tautological": False,
                        "after_ensures_tautological": False,
                        "req_before_implies_after": False,
                        "req_after_implies_before": True,
                        "ens_after_implies_before_on_after_req": True,
                        "ens_before_implies_after_on_after_req": True,
                    },
                    "interpretation_ceiling": "unit-test fixture",
                },
            )
        )
    return tuple(out)


def _cohort_seed_dict() -> dict:
    keys = (
        "case_key",
        "category",
        "expected_verdict",
        "atom",
        "domain_context",
        "source_snippet",
        "before_contract",
        "after_contract",
        "failure_classification",
        "counterexample_summary",
        "reference_rationale",
    )
    return {
        "schema": SCHEMA_COHORT_SEED,
        "cohort_id": "unit-test-cohort",
        "cases": [{key: getattr(case, key) for key in keys} for case in DEFAULT_COHORT],
    }


def _fake_agent_report(case: dict) -> dict:
    if case["category"] == "missing_assumption":
        relation = "domain_narrowing_with_guard"
        is_weakening = False
        eligible = True
    elif case["category"] == "weakening":
        relation = "weakening"
        is_weakening = True
        eligible = False
    else:
        relation = "incomparable"
        is_weakening = False
        eligible = False
    checks = {
        "after_requires_satisfiable": True,
        "after_contract_satisfiable": True,
        "after_contract_realizable": True,
        "before_requires_satisfiable": True,
        "before_ensures_tautological": False,
        "after_ensures_tautological": False,
        "req_before_implies_after": False,
        "req_after_implies_before": True,
        "ens_after_implies_before_on_after_req": True,
        "ens_before_implies_after_on_after_req": True,
    }
    return {
        "schema": "mumei-agent.spec-strength/v1",
        "atom": case["atom"],
        "before_spec_sha256": hashlib.sha256((case["case_key"] + ":before").encode()).hexdigest(),
        "after_spec_sha256": hashlib.sha256((case["case_key"] + ":after").encode()).hexdigest(),
        "strength_relation": relation,
        "is_weakening": is_weakening,
        "vacuity_checked": True,
        "vacuous": False,
        "contract_satisfiable": True,
        "auto_provisional_eligible": eligible,
        "reasons": [f"fixture relation {relation}"],
        "checks": checks,
        "interpretation_ceiling": "unit-test fixture",
    }


def _patch_agent_z3(monkeypatch, report_mutator=None) -> None:
    def fake_run(seed_cases, *, agent_python, agent_repo, timeout_ms):
        reports = [_fake_agent_report(case) for case in seed_cases]
        if report_mutator is not None:
            report_mutator(reports)
        return "5.4.1-test", reports

    monkeypatch.setattr(t7, "_run_agent_z3_comparisons", fake_run)
    monkeypatch.setattr(t7, "_git_head_sha", lambda _repo: "0" * 40)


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
    assert template["reviewer_is_independent_human"] is False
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
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": rows_a,
    }
    sheet_b = {
        **template,
        "reviewer_id": "human-bob",
        "reviewer_is_independent_human": True,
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
        "reviewer_is_independent_human": True,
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
        "reviewer_is_independent_human": True,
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
            "--salt",
            "0123456789abcdef0123456789abcdef",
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
    assert score_data["digest_pins"]["cohort_file_sha256"] == hashlib.sha256(
        cohort_file.read_bytes()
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
            "--salt",
            "0123456789abcdef0123456789abcdef",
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
            "--salt",
            "0123456789abcdef0123456789abcdef",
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




def test_cohort_seed_loader_fail_closed_on_schema_shape_and_integrity(tmp_path: Path) -> None:
    valid = _cohort_seed_dict()
    valid["cases"][0]["before_contract"] += "\n"
    valid_path = tmp_path / "valid_seed.json"
    valid_path.write_text(json.dumps(valid), encoding="utf-8")
    loaded = load_cohort_seed(valid_path)
    assert loaded["schema"] == SCHEMA_COHORT_SEED
    assert len(loaded["cases"]) == len(DEFAULT_COHORT)
    assert loaded["cases"][0]["before_contract"] == valid["cases"][0]["before_contract"]

    mutations = []

    def wrong_schema(seed: dict) -> None:
        seed["schema"] = "mumei-demo.t7c2-cohort-seed/v1"

    mutations.append((wrong_schema, "schema"))

    def too_few(seed: dict) -> None:
        seed["cases"] = seed["cases"][: MIN_COHORT_SIZE - 1]

    mutations.append((too_few, "minimum"))

    def missing_category(seed: dict) -> None:
        for case in seed["cases"]:
            if case["category"] == "implementation_bug":
                case["category"] = "missing_assumption"

    mutations.append((missing_category, "missing required categories"))

    def duplicate_key(seed: dict) -> None:
        seed["cases"][1]["case_key"] = seed["cases"][0]["case_key"]

    mutations.append((duplicate_key, "duplicate"))

    def forbidden_z3_field(seed: dict) -> None:
        seed["cases"][0]["z3_strength_report"] = {"solver_engine": "z3"}

    mutations.append((forbidden_z3_field, "must not pre-declare"))

    def unknown_case_key(seed: dict) -> None:
        seed["cases"][0]["review_hint"] = "approve"

    mutations.append((unknown_case_key, "unknown keys"))

    def verdict_spoiler(seed: dict) -> None:
        seed["cases"][0]["strength_summary"] = "The right answer is approve_spec_change."

    mutations.append((verdict_spoiler, "ground-truth spoilers"))

    def negative_control_spoiler(seed: dict) -> None:
        seed["cases"][0]["domain_context"] = "This is a negative control for reviewers."

    mutations.append((negative_control_spoiler, "negative control"))

    def bug_comment_spoiler(seed: dict) -> None:
        seed["cases"][0]["source_snippet"] += "\n# bug: subtracts instead of adds"

    mutations.append((bug_comment_spoiler, "# bug"))

    def blank_atom(seed: dict) -> None:
        seed["cases"][0]["atom"] = "  "

    mutations.append((blank_atom, "non-empty string"))

    def invalid_verdict(seed: dict) -> None:
        seed["cases"][0]["expected_verdict"] = "approve_spec_chagne"

    mutations.append((invalid_verdict, "invalid expected_verdict"))

    def unsafe_case_key(seed: dict) -> None:
        seed["cases"][0]["case_key"] = "../escape"

    mutations.append((unsafe_case_key, "unsafe case_key"))

    def unknown_top_level(seed: dict) -> None:
        seed["private_notes"] = "not part of schema"

    mutations.append((unknown_top_level, "unknown top-level keys"))

    def missing_required(seed: dict) -> None:
        del seed["cases"][0]["reference_rationale"]

    mutations.append((missing_required, "missing required keys"))

    for idx, (mutate, expected) in enumerate(mutations):
        bad = copy.deepcopy(valid)
        mutate(bad)
        path = tmp_path / f"bad_seed_{idx}.json"
        path.write_text(json.dumps(bad), encoding="utf-8")
        with pytest.raises(ValueError, match=re.escape(expected)):
            load_cohort_seed(path)


def test_build_cohort_from_seed_attaches_sanitized_real_shaped_z3_reports(monkeypatch, tmp_path: Path) -> None:
    _patch_agent_z3(monkeypatch)
    seed = _cohort_seed_dict()
    seed["cases"][0]["strength_summary"] = "Custom reviewer-neutral strength summary."

    built = build_cohort_from_seed(
        seed,
        agent_python=tmp_path / "python",
        agent_repo=tmp_path,
        z3_timeout_ms=1234,
    )

    assert built["schema"] == SCHEMA_BUILT_COHORT
    assert built["cohort_id"] == "unit-test-cohort"
    assert len(built["cases"]) == len(DEFAULT_COHORT)
    assert built["generator"]["comparison_schema"] == "mumei-agent.spec-strength/v1"
    assert built["generator"]["z3_version"] == "5.4.1-test"
    assert built["generator"]["z3_timeout_ms"] == 1234
    assert len(built["generator"]["tool_sha256"]) == 64
    assert len(built["generator"]["seed_canonical_sha256"]) == 64

    first = built["cases"][0]
    assert first["strength_summary"] == "Custom reviewer-neutral strength summary."
    assert first["auto_provisional_eligible"] is True
    z3_report = first["z3_strength_report"]
    assert z3_report["solver_engine"] == "z3"
    assert z3_report["comparison_schema"] == "mumei-agent.spec-strength/v1"
    assert z3_report["relation"] == "domain_narrowing_with_guard"
    assert z3_report["before_requires_satisfiable"] is True
    assert z3_report["after_requires_satisfiable"] is True
    assert z3_report["weakening_detected"] is False
    assert z3_report["vacuity_detected"] is False
    assert len(z3_report["raw_report_sha256"]) == 64
    raw_report = first["z3_raw_strength_report"]
    assert raw_report["auto_provisional_eligible"] is True
    assert hashlib.sha256(
        (json.dumps(raw_report, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")
    ).hexdigest() == z3_report["raw_report_sha256"]
    assert "auto_provisional_eligible" not in _walk_keys(z3_report)
    assert "expected_verdict" not in _walk_keys(z3_report)
    assert "reference_rationale" not in _walk_keys(z3_report)

    parsed = parse_external_cohort(built)
    manifest, packets, answer_key, _template = build_blinded_bundle(
        cohort=parsed,
        rehearsal_only=False,
    )
    assert manifest["z3_strength_reports_verified"] is True
    assert answer_key["rehearsal_only"] is False
    assert all(pkt["strength_report"]["provenance"] == "z3_compare_spec_strength" for pkt in packets)
    for pkt in packets:
        assert not (_walk_keys(pkt) & BLINDED_FORBIDDEN_KEYS)


def test_build_cohort_from_seed_derives_default_strength_summary(monkeypatch, tmp_path: Path) -> None:
    _patch_agent_z3(monkeypatch)
    built = build_cohort_from_seed(
        _cohort_seed_dict(),
        agent_python=tmp_path / "python",
        agent_repo=tmp_path,
    )
    assert built["cases"][0]["strength_summary"] == "fixture relation domain_narrowing_with_guard"
    relations = {case["category"]: case["strength_relation"] for case in built["cases"]}
    assert relations["missing_assumption"] == "domain_narrowing_with_guard"
    assert relations["weakening"] == "weakening"
    assert relations["implementation_bug"] == "incomparable"
    eligibility = {case["category"]: case["auto_provisional_eligible"] for case in built["cases"]}
    assert eligibility == {
        "missing_assumption": True,
        "weakening": False,
        "implementation_bug": False,
    }


def test_build_cohort_from_seed_rejects_not_checkable_or_unknown_satisfiability(monkeypatch, tmp_path: Path) -> None:
    def mutate_not_checkable(reports: list[dict]) -> None:
        reports[0]["strength_relation"] = "not_checkable"

    _patch_agent_z3(monkeypatch, mutate_not_checkable)
    with pytest.raises(ValueError, match="not_checkable"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def mutate_missing_before_sat(reports: list[dict]) -> None:
        reports[0]["checks"]["before_requires_satisfiable"] = None

    _patch_agent_z3(monkeypatch, mutate_missing_before_sat)
    with pytest.raises(ValueError, match="before_requires_satisfiable"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def mutate_unknown_relation(reports: list[dict]) -> None:
        reports[0]["strength_relation"] = "solver_says_trust_me"

    _patch_agent_z3(monkeypatch, mutate_unknown_relation)
    with pytest.raises(ValueError, match="unknown"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def mutate_string_auto_flag(reports: list[dict]) -> None:
        reports[0]["auto_provisional_eligible"] = "true"

    _patch_agent_z3(monkeypatch, mutate_string_auto_flag)
    with pytest.raises(ValueError, match="auto_provisional_eligible"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def mutate_missing_check(reports: list[dict]) -> None:
        del reports[0]["checks"]["req_before_implies_after"]

    _patch_agent_z3(monkeypatch, mutate_missing_check)
    with pytest.raises(ValueError, match="req_before_implies_after"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )


def test_build_cohort_from_seed_rejects_mechanically_inconsistent_reference_labels(monkeypatch, tmp_path: Path) -> None:
    def missing_control_not_eligible(reports: list[dict]) -> None:
        reports[0]["auto_provisional_eligible"] = False

    _patch_agent_z3(monkeypatch, missing_control_not_eligible)
    with pytest.raises(ValueError, match="not auto-provisional eligible"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def weakening_not_weakening(reports: list[dict]) -> None:
        for idx, case in enumerate(_cohort_seed_dict()["cases"]):
            if case["category"] == "weakening":
                reports[idx]["strength_relation"] = "incomparable"
                reports[idx]["is_weakening"] = False

    _patch_agent_z3(monkeypatch, weakening_not_weakening)
    with pytest.raises(ValueError, match="weakening negative control"):
        build_cohort_from_seed(
            _cohort_seed_dict(),
            agent_python=tmp_path / "python",
            agent_repo=tmp_path,
        )

    def implementation_bug_eligible(reports: list[dict]) -> None:
        for idx, case in enumerate(_cohort_seed_dict()["cases"]):
            if case["category"] == "implementation_bug":
                reports[idx]["auto_provisional_eligible"] = True
                break

    # Specification-only Z3 evidence must not invalidate an implementation-bug
    # adjudication: implementation correctness is outside the comparison's ceiling.
    _patch_agent_z3(monkeypatch, implementation_bug_eligible)
    built = build_cohort_from_seed(
        _cohort_seed_dict(),
        agent_python=tmp_path / "python",
        agent_repo=tmp_path,
    )
    assert any(
        case["category"] == "implementation_bug" and case["auto_provisional_eligible"] is True
        for case in built["cases"]
    )


def test_generate_from_seed_main_end_to_end_and_ground_truth_path_safety(monkeypatch, tmp_path: Path, capsys) -> None:
    _patch_agent_z3(monkeypatch)
    seed_path = tmp_path / "private" / "seed.json"
    seed_path.parent.mkdir()
    seed_path.write_text(json.dumps(_cohort_seed_dict()), encoding="utf-8")
    out_dir = tmp_path / "bundle"
    answer_key = tmp_path / "private" / "answer_key.json"
    cohort_out = tmp_path / "private" / "built_cohort.json"
    (tmp_path / "agent").mkdir()
    (tmp_path / "agent" / "spec_strength.py").write_text("# test placeholder\n", encoding="utf-8")

    rc = t7.main(
        [
            "generate-from-seed",
            "--seed-file",
            str(seed_path),
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(answer_key),
            "--cohort-out",
            str(cohort_out),
            "--salt",
            "0123456789abcdef0123456789abcdef",
            "--mumei-agent-repo",
            str(tmp_path),
            "--mumei-agent-python",
            sys.executable,
        ]
    )
    assert rc == 0
    stdout = capsys.readouterr().out
    assert "rehearsal_only=False" in stdout
    assert "cohort_sha256=" in stdout

    built = json.loads(cohort_out.read_text(encoding="utf-8"))
    manifest = json.loads((out_dir / "packets_manifest.json").read_text(encoding="utf-8"))
    assert built["schema"] == SCHEMA_BUILT_COHORT
    assert manifest["cohort_file_sha256"] == hashlib.sha256(cohort_out.read_bytes()).hexdigest()
    assert manifest["z3_strength_reports_verified"] is True
    assert answer_key.is_file()

    # Private ground-truth paths must never be inside the reviewer bundle directory.
    rc_bad = t7.main(
        [
            "generate-from-seed",
            "--seed-file",
            str(seed_path),
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(out_dir / "answer_key.json"),
            "--cohort-out",
            str(cohort_out),
            "--mumei-agent-repo",
            str(tmp_path),
            "--mumei-agent-python",
            sys.executable,
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert rc_bad == 1
    assert "outside --out-dir" in capsys.readouterr().err


def test_generate_external_cohort_manifest_pins_exact_cohort_file_digest(tmp_path: Path, capsys) -> None:
    cohort_file = tmp_path / "private_cohort.json"
    cohort_file.write_text(
        json.dumps([dataclasses.asdict(c) for c in _z3_backed_external_cohort()], indent=2),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"
    answer_key = tmp_path / "private" / "answer_key.json"
    rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(cohort_file),
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(answer_key),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert rc == 0
    manifest = json.loads((out_dir / "packets_manifest.json").read_text(encoding="utf-8"))
    assert manifest["cohort_file_sha256"] == hashlib.sha256(cohort_file.read_bytes()).hexdigest()


def test_built_cohort_document_validation_rejects_tampering_and_incomplete_provenance(monkeypatch, tmp_path: Path) -> None:
    _patch_agent_z3(monkeypatch)
    built = build_cohort_from_seed(
        _cohort_seed_dict(),
        agent_python=tmp_path / "python",
        agent_repo=tmp_path,
    )
    assert len(parse_external_cohort(built)) == len(DEFAULT_COHORT)

    tampered_raw = copy.deepcopy(built)
    tampered_raw["cases"][0]["z3_raw_strength_report"]["strength_relation"] = "equivalent"
    with pytest.raises(ValueError, match="raw_report_sha256"):
        parse_external_cohort(tampered_raw)

    tampered_sanitized = copy.deepcopy(built)
    tampered_sanitized["cases"][0]["z3_strength_report"]["relation"] = "equivalent"
    with pytest.raises(ValueError, match="sanitized relation"):
        parse_external_cohort(tampered_sanitized)

    missing_raw = copy.deepcopy(built)
    del missing_raw["cases"][0]["z3_raw_strength_report"]
    with pytest.raises(ValueError, match="z3_raw_strength_report"):
        parse_external_cohort(missing_raw)

    missing_generator = copy.deepcopy(built)
    del missing_generator["generator"]
    with pytest.raises(ValueError, match="generator provenance"):
        parse_external_cohort(missing_generator)

    undersized = copy.deepcopy(built)
    undersized["cases"] = undersized["cases"][: MIN_COHORT_SIZE - 1]
    with pytest.raises(ValueError, match="minimum"):
        parse_external_cohort(undersized)

    missing_category = copy.deepcopy(built)
    for case in missing_category["cases"]:
        if case["category"] == "implementation_bug":
            case["category"] = "missing_assumption"
    with pytest.raises(ValueError, match="missing required categories"):
        parse_external_cohort(missing_category)

    bad_commit = copy.deepcopy(built)
    bad_commit["generator"]["mumei_agent_commit"] = "not-a-commit"
    with pytest.raises(ValueError, match="mumei_agent_commit"):
        parse_external_cohort(bad_commit)

    bad_timeout = copy.deepcopy(built)
    bad_timeout["generator"]["z3_timeout_ms"] = 0
    with pytest.raises(ValueError, match="z3_timeout_ms"):
        parse_external_cohort(bad_timeout)

    tampered_top_relation = copy.deepcopy(built)
    tampered_top_relation["cases"][0]["strength_relation"] = "equivalent"
    with pytest.raises(ValueError, match="top-level strength_relation"):
        parse_external_cohort(tampered_top_relation)

    tampered_top_auto = copy.deepcopy(built)
    current_auto = tampered_top_auto["cases"][0]["auto_provisional_eligible"]
    tampered_top_auto["cases"][0]["auto_provisional_eligible"] = not current_auto
    with pytest.raises(ValueError, match="top-level auto_provisional_eligible"):
        parse_external_cohort(tampered_top_auto)

    malformed_raw = copy.deepcopy(built)
    del malformed_raw["cases"][0]["z3_raw_strength_report"]["checks"]["before_requires_satisfiable"]
    with pytest.raises(ValueError, match="before_requires_satisfiable"):
        parse_external_cohort(malformed_raw)

    tampered_atom = copy.deepcopy(built)
    tampered_atom["cases"][0]["atom"] = "different_atom"
    with pytest.raises(ValueError, match="top-level atom"):
        parse_external_cohort(tampered_atom)

    tampered_reasons = copy.deepcopy(built)
    tampered_reasons["cases"][0]["z3_strength_report"]["reasons"] = ["tampered reviewer-facing reason"]
    with pytest.raises(ValueError, match="not exactly derived"):
        parse_external_cohort(tampered_reasons)

    tampered_checks = copy.deepcopy(built)
    tampered_checks["cases"][0]["z3_strength_report"]["checks"]["after_requires_satisfiable"] = False
    with pytest.raises(ValueError, match="not exactly derived"):
        parse_external_cohort(tampered_checks)


def test_generate_external_cohort_requires_private_answer_key_outside_bundle(tmp_path: Path, capsys) -> None:
    cohort_file = tmp_path / "private_cohort.json"
    cohort_file.write_text(
        json.dumps([dataclasses.asdict(c) for c in _z3_backed_external_cohort()], indent=2),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"

    missing_key_rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(cohort_file),
            "--out-dir",
            str(out_dir),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert missing_key_rc == 1
    assert "--answer-key-out is required" in capsys.readouterr().err

    inside_key_rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(cohort_file),
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(out_dir / "answer_key.json"),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert inside_key_rc == 1
    assert "--answer-key-out must be outside" in capsys.readouterr().err

    inside_cohort_dir = out_dir / "private"
    inside_cohort_dir.mkdir(parents=True)
    inside_cohort = inside_cohort_dir / "cohort.json"
    inside_cohort.write_text(cohort_file.read_text(encoding="utf-8"), encoding="utf-8")
    inside_cohort_rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(inside_cohort),
            "--out-dir",
            str(out_dir),
            "--answer-key-out",
            str(tmp_path / "answer_key.json"),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert inside_cohort_rc == 1
    assert "--cohort-file must be outside" in capsys.readouterr().err


def test_identical_contracts_are_allowed_for_implementation_bug_audit_decisions(monkeypatch, tmp_path: Path) -> None:
    # T7 C2 also covers audit decision packets. A fix_implementation row can
    # have no spec delta because the specification was already right; rejecting
    # identical contracts would confuse packet shape with the measured decision.
    seed = _cohort_seed_dict()
    impl = next(case for case in seed["cases"] if case["category"] == "implementation_bug")
    impl["after_contract"] = impl["before_contract"]
    seed_path = tmp_path / "seed_identical_impl.json"
    seed_path.write_text(json.dumps(seed), encoding="utf-8")
    loaded = load_cohort_seed(seed_path)

    _patch_agent_z3(monkeypatch)
    built = build_cohort_from_seed(
        loaded,
        agent_python=tmp_path / "python",
        agent_repo=tmp_path,
    )
    assert any(
        case["category"] == "implementation_bug" and case["before_contract"] == case["after_contract"]
        for case in built["cases"]
    )


def test_generate_external_cohort_rejects_malformed_z3_reports_before_packaging(tmp_path: Path, capsys) -> None:
    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]
    cases[0]["z3_strength_report"] = {"solver_engine": "z3"}
    cases[1]["z3_strength_report"] = None
    cohort_file = tmp_path / "bad_z3_cohort.json"
    cohort_file.write_text(json.dumps(cases), encoding="utf-8")

    rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(cohort_file),
            "--out-dir",
            str(tmp_path / "out"),
            "--answer-key-out",
            str(tmp_path / "answer_key.json"),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert rc == 1
    stderr = capsys.readouterr().err
    assert "missing/malformed Z3" in stderr
    assert cases[0]["case_key"] in stderr
    assert cases[1]["case_key"] in stderr
    assert not (tmp_path / "out" / "packets_manifest.json").exists()


def test_mumei_agent_python_resolution_preserves_venv_symlink(tmp_path: Path) -> None:
    venv_bin = tmp_path / ".venv" / "bin"
    venv_bin.mkdir(parents=True)
    link = venv_bin / "python"
    link.symlink_to(Path(sys.executable))

    resolved = t7._resolve_mumei_agent_python(tmp_path)
    assert resolved == link.absolute()
    assert resolved != Path(sys.executable).resolve()

    with pytest.raises(ValueError, match="Python interpreter not found"):
        t7._resolve_mumei_agent_python(tmp_path / "missing")


def test_run_agent_z3_comparisons_rejects_nonpositive_timeout(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        t7._run_agent_z3_comparisons(
            [],
            agent_python=Path(sys.executable),
            agent_repo=tmp_path,
            timeout_ms=0,
        )


def test_write_blinded_bundle_removes_stale_generated_packets_on_rerun(tmp_path: Path) -> None:
    out_dir = tmp_path / "blinded"
    write_blinded_bundle(out_dir)
    assert len(list((out_dir / "packets").glob("pkt-*.json"))) == len(DEFAULT_COHORT)

    smaller = DEFAULT_COHORT[: len(DEFAULT_COHORT) - 1]
    write_blinded_bundle(out_dir, cohort=smaller, rehearsal_only=True)
    packet_files = sorted((out_dir / "packets").glob("pkt-*.json"))
    manifest = json.loads((out_dir / "packets_manifest.json").read_text(encoding="utf-8"))
    assert len(packet_files) == len(smaller)
    assert len(manifest["packets"]) == len(smaller)
    assert {path.name for path in packet_files} == {f"{entry['packet_id']}.json" for entry in manifest["packets"]}

    # Non-generated reviewer notes in the same directory are not deleted.
    notes = out_dir / "packets" / "README-reviewer.txt"
    notes.write_text("read me", encoding="utf-8")
    victim = tmp_path / "symlink-target.json"
    dangling_link = out_dir / "packets" / "pkt-dangling.json"
    dangling_link.symlink_to(victim)
    write_blinded_bundle(out_dir, cohort=smaller, rehearsal_only=True)
    assert notes.is_file()
    assert not victim.exists()
    assert not dangling_link.is_symlink()


def test_write_blinded_bundle_refuses_unrelated_json_in_packet_directory(tmp_path: Path) -> None:
    out_dir = tmp_path / "blinded"
    packets_dir = out_dir / "packets"
    packets_dir.mkdir(parents=True)
    (packets_dir / "old-handwritten.json").write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="non-generator JSON"):
        write_blinded_bundle(out_dir)
    assert (packets_dir / "old-handwritten.json").is_file()


def test_plain_external_cohort_enforces_preregistered_size_and_category_floor() -> None:
    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]

    with pytest.raises(ValueError, match="minimum"):
        parse_external_cohort(cases[: MIN_COHORT_SIZE - 1])

    missing_category = copy.deepcopy(cases)
    for item in missing_category:
        if item["category"] == "implementation_bug":
            item["category"] = "missing_assumption"
    with pytest.raises(ValueError, match="missing required categories: implementation_bug"):
        parse_external_cohort(missing_category)


def test_plain_external_cohort_rejects_coercible_field_types_and_relation_mismatch() -> None:
    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]

    string_auto = copy.deepcopy(cases)
    string_auto[0]["auto_provisional_eligible"] = "false"
    with pytest.raises(ValueError, match="auto_provisional_eligible must be a boolean"):
        parse_external_cohort(string_auto)

    null_source = copy.deepcopy(cases)
    null_source[0]["source_snippet"] = None
    with pytest.raises(ValueError, match="source_snippet must be a non-empty string"):
        parse_external_cohort(null_source)

    mismatched_relation = copy.deepcopy(cases)
    mismatched_relation[0]["strength_relation"] = "equivalent"
    with pytest.raises(ValueError, match="strength_relation does not match"):
        parse_external_cohort(mismatched_relation)


def test_score_cli_binds_answer_key_to_exact_input_bytes_not_reformatted_json(tmp_path: Path) -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(
        cohort=cohort,
        rehearsal_only=False,
    )
    manifest_path = tmp_path / "packets_manifest.json"
    answer_path = tmp_path / "answer_key.json"
    sheet_path = tmp_path / "verdicts.json"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    # Reformat the same JSON object with compact separators. Semantically it is
    # unchanged, but its artifact digest no longer matches the generated pin.
    answer_path.write_text(json.dumps(answer_key, separators=(",", ":")), encoding="utf-8")
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": entry["packet_id"],
                "verdict": entry["expected_verdict"],
                "duration_seconds": 20.0,
                "rationale": "Checked the contract transition.",
            }
            for entry in answer_key["entries"]
        ],
    }
    sheet_path.write_text(json.dumps(sheet, indent=2) + "\n", encoding="utf-8")

    proc = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "score",
            "--manifest",
            str(manifest_path),
            "--answer-key",
            str(answer_path),
            "--verdicts",
            str(sheet_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    report = json.loads(proc.stdout)
    assert report["t7_c2_status"] == "not-measurable"
    assert any("answer_key sha256" in problem for problem in report["problems"])
    assert report["digest_pins"]["answer_key_sha256"] == hashlib.sha256(answer_path.read_bytes()).hexdigest()


def test_write_blinded_bundle_core_enforces_external_answer_key_separation(tmp_path: Path) -> None:
    cohort = _z3_backed_external_cohort()
    with pytest.raises(ValueError, match="explicit and outside out_dir"):
        write_blinded_bundle(tmp_path / "out", cohort=cohort, rehearsal_only=False)
    with pytest.raises(ValueError, match="explicit and outside out_dir"):
        write_blinded_bundle(
            tmp_path / "out",
            answer_key_path=tmp_path / "out" / "private_key.json",
            cohort=cohort,
            rehearsal_only=False,
        )
    assert not (tmp_path / "out" / "packets_manifest.json").exists()


def test_git_head_sha_fails_closed_when_agent_checkout_commit_cannot_be_pinned(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="cannot pin git HEAD"):
        t7._git_head_sha(tmp_path)


def test_seed_and_score_inputs_reject_duplicate_json_object_keys(tmp_path: Path) -> None:
    seed_path = tmp_path / "dup_seed.json"
    seed_path.write_text(
        '{"schema":"mumei-demo.t7c2-cohort-seed/v0","schema":"duplicate","cases":[]}',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="duplicate JSON object key"):
        load_cohort_seed(seed_path)

    proc = subprocess.run(
        [
            sys.executable,
            "scripts/t7c2_blinded_packets.py",
            "score",
            "--manifest",
            str(seed_path),
            "--answer-key",
            str(seed_path),
            "--verdicts",
            str(seed_path),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1
    assert "duplicate JSON object key" in proc.stderr

    nan_path = tmp_path / "nan.json"
    nan_path.write_text('{"schema":"x","duration_seconds":NaN}', encoding="utf-8")
    with pytest.raises(ValueError, match="non-standard JSON numeric constant"):
        t7._loads_json_strict(nan_path.read_text(encoding="utf-8"))


def test_external_z3_report_with_ground_truth_or_unknown_keys_is_rejected_before_packaging(tmp_path: Path, capsys) -> None:
    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]
    cases[0]["z3_strength_report"]["auto_provisional_eligible"] = True
    cases[1]["z3_strength_report"]["z3_raw_strength_report"] = {"private": True}
    cases[2]["z3_strength_report"]["category"] = "weakening"
    cases[3]["z3_strength_report"]["checks"]["auto_provisional_eligible"] = False
    cohort_file = tmp_path / "leaky_z3_cohort.json"
    cohort_file.write_text(json.dumps(cases), encoding="utf-8")

    rc = t7.main(
        [
            "generate",
            "--cohort-file",
            str(cohort_file),
            "--out-dir",
            str(tmp_path / "out"),
            "--answer-key-out",
            str(tmp_path / "answer_key.json"),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert rc == 1
    stderr = capsys.readouterr().err
    assert "missing/malformed Z3" in stderr
    assert cases[0]["case_key"] in stderr
    assert cases[1]["case_key"] in stderr
    assert cases[2]["case_key"] in stderr
    assert cases[3]["case_key"] in stderr
    assert not (tmp_path / "out" / "packets_manifest.json").exists()


def test_plain_external_cohort_and_z3_report_reject_reviewer_visible_spoilers() -> None:
    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]

    visible = copy.deepcopy(cases)
    visible[0]["domain_context"] = "The correct verdict is fix implementation."
    with pytest.raises(ValueError, match="reviewer-visible ground-truth spoilers"):
        parse_external_cohort(visible)

    report_spoiler = copy.deepcopy(cases)
    report_spoiler[0]["z3_strength_report"]["reasons"] = ["right answer: reject spec change"]
    assert not t7._is_valid_z3_strength_report(report_spoiler[0]["z3_strength_report"])


def test_generate_external_cohort_requires_strong_private_nondefault_salt(tmp_path: Path, capsys) -> None:
    cohort_file = tmp_path / "private_cohort.json"
    cohort_file.write_text(
        json.dumps([dataclasses.asdict(c) for c in _z3_backed_external_cohort()], indent=2),
        encoding="utf-8",
    )
    base_args = [
        "generate",
        "--cohort-file",
        str(cohort_file),
        "--out-dir",
        str(tmp_path / "out"),
        "--answer-key-out",
        str(tmp_path / "answer_key.json"),
    ]
    assert t7.main(base_args) == 1
    assert "--salt is required" in capsys.readouterr().err

    assert t7.main([*base_args, "--salt", t7.DEFAULT_REHEARSAL_SALT]) == 1
    assert "rehearsal default" in capsys.readouterr().err

    assert t7.main([*base_args, "--salt", "0123456789abcdef"]) == 1
    assert "at least 32 lowercase hex" in capsys.readouterr().err

    assert t7.main([*base_args, "--salt", "not-hex-not-hex-not-hex-not-hex!!"]) == 1
    assert "at least 32 lowercase hex" in capsys.readouterr().err


def test_private_answer_key_and_built_cohort_files_are_owner_only(tmp_path: Path, monkeypatch) -> None:
    out_dir = tmp_path / "bundle"
    key_path = tmp_path / "private" / "answer_key.json"
    write_blinded_bundle(
        out_dir,
        answer_key_path=key_path,
        cohort=_z3_backed_external_cohort(),
        rehearsal_only=False,
    )
    assert key_path.stat().st_mode & 0o777 == 0o600

    _patch_agent_z3(monkeypatch)
    seed_path = tmp_path / "private" / "seed.json"
    seed_path.write_text(json.dumps(_cohort_seed_dict()), encoding="utf-8")
    cohort_out = tmp_path / "private" / "built_cohort.json"
    (tmp_path / "agent").mkdir(exist_ok=True)
    (tmp_path / "agent" / "spec_strength.py").write_text("# test placeholder\n", encoding="utf-8")
    rc = t7.main(
        [
            "build-cohort",
            "--seed-file",
            str(seed_path),
            "--output",
            str(cohort_out),
            "--mumei-agent-repo",
            str(tmp_path),
            "--mumei-agent-python",
            sys.executable,
        ]
    )
    assert rc == 0
    assert cohort_out.stat().st_mode & 0o777 == 0o600


def test_private_output_write_refuses_symlink_target(tmp_path: Path) -> None:
    victim = tmp_path / "victim.json"
    victim.write_text("do not overwrite", encoding="utf-8")
    link = tmp_path / "answer-key-link.json"
    link.symlink_to(victim)

    with pytest.raises(ValueError, match="must not be a symlink"):
        write_blinded_bundle(
            tmp_path / "out",
            answer_key_path=link,
            cohort=_z3_backed_external_cohort(),
            rehearsal_only=False,
        )
    assert victim.read_text(encoding="utf-8") == "do not overwrite"


def test_score_rejects_duplicate_packet_ids_in_manifest_or_answer_key() -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(cohort=cohort, rehearsal_only=False)
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": entry["packet_id"],
                "verdict": entry["expected_verdict"],
                "duration_seconds": 20.0,
                "rationale": "Checked.",
            }
            for entry in answer_key["entries"]
        ],
    }

    duplicate_key = copy.deepcopy(answer_key)
    duplicate_key["entries"].append(copy.deepcopy(duplicate_key["entries"][0]))
    report = score_reviewer_verdicts(manifest=manifest, answer_key=duplicate_key, verdict_sheets=[sheet])
    assert report["t7_c2_status"] == "not-measurable"
    assert any("answer_key contains duplicate packet_id" in p for p in report["problems"])

    duplicate_manifest = copy.deepcopy(manifest)
    duplicate_manifest["packets"].append(copy.deepcopy(duplicate_manifest["packets"][0]))
    report = score_reviewer_verdicts(manifest=duplicate_manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["t7_c2_status"] == "not-measurable"
    assert any("manifest contains duplicate packet_id" in p for p in report["problems"])


def test_score_rejects_non_list_manifest_packets_and_answer_entries() -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(cohort=cohort, rehearsal_only=False)

    bad_key = copy.deepcopy(answer_key)
    bad_key["entries"] = None
    report = score_reviewer_verdicts(manifest=manifest, answer_key=bad_key, verdict_sheets=[])
    assert any("answer_key entries must be a list" in p for p in report["problems"])

    bad_manifest = copy.deepcopy(manifest)
    bad_manifest["packets"] = None
    report = score_reviewer_verdicts(manifest=bad_manifest, answer_key=answer_key, verdict_sheets=[])
    assert any("manifest packets must be a list" in p for p in report["problems"])


def test_generate_rejects_answer_key_path_identical_to_cohort_file(tmp_path: Path) -> None:
    cohort_path = tmp_path / "private" / "cohort.json"
    cohort_path.parent.mkdir()
    cohort_path.write_text(json.dumps([dataclasses.asdict(c) for c in _z3_backed_external_cohort()]), encoding="utf-8")
    exit_code = t7.main(
        [
            "generate",
            "--out-dir",
            str(tmp_path / "bundle"),
            "--cohort-file",
            str(cohort_path),
            "--answer-key-out",
            str(cohort_path),
            "--salt",
            "0123456789abcdef0123456789abcdef",
        ]
    )
    assert exit_code == 1
    assert cohort_path.exists()


def test_score_rejects_incomplete_packet_coverage_even_at_minimum_cohort_size() -> None:
    cohort = _z3_backed_external_cohort()
    manifest, _packets, answer_key, _template = build_blinded_bundle(cohort=cohort, rehearsal_only=False)
    omitted = answer_key["entries"][0]["packet_id"]
    sheet = {
        "schema": SCHEMA_VERDICT_SHEET,
        "reviewer_id": "human-alice",
        "reviewer_is_independent_human": True,
        "not_packet_author_attestation": True,
        "verdicts": [
            {
                "packet_id": entry["packet_id"],
                "verdict": entry["expected_verdict"],
                "duration_seconds": 20.0,
                "rationale": "Checked.",
            }
            for entry in answer_key["entries"][1:]
        ],
    }
    report = score_reviewer_verdicts(manifest=manifest, answer_key=answer_key, verdict_sheets=[sheet])
    assert report["t7_c2_status"] == "not-measurable"
    assert any("unscored manifest packets remain" in p and omitted in p for p in report["problems"])


def test_non_rehearsal_packet_generation_fails_instead_of_degrading_invalid_z3_evidence(tmp_path: Path) -> None:
    cohort = list(_z3_backed_external_cohort())
    cohort[0] = dataclasses.replace(
        cohort[0],
        z3_strength_report={
            **cohort[0].z3_strength_report,
            "reasons": ["right answer: reject spec change"],
        },
    )
    with pytest.raises(ValueError, match="valid closed-world Z3"):
        write_blinded_bundle(
            tmp_path / "out",
            answer_key_path=tmp_path / "private" / "answer_key.json",
            cohort=tuple(cohort),
            rehearsal_only=False,
        )
    assert not (tmp_path / "out" / "packets_manifest.json").exists()


def test_seed_and_external_cohort_reject_unknown_category_strings(tmp_path: Path) -> None:
    seed = _cohort_seed_dict()
    seed["cases"][0]["category"] = "missing-assumption"
    seed_path = tmp_path / "seed.json"
    seed_path.write_text(json.dumps(seed), encoding="utf-8")
    with pytest.raises(ValueError, match="invalid category"):
        t7.load_cohort_seed(seed_path)

    cases = [dataclasses.asdict(c) for c in _z3_backed_external_cohort()]
    cases[0]["category"] = "missing-assumption"
    with pytest.raises(ValueError, match="invalid category"):
        parse_external_cohort(cases)
