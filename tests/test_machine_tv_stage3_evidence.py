"""Independent digest-pin and recomputation tests for Machine-TV Stage 3 measurement."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROOF_DIR = REPO_ROOT / "proofs" / "machine_tv_stage3_v075"
BENCH_PATH = PROOF_DIR / "machine_tv_bench.json"
STAGE3_PATH = PROOF_DIR / "stage3_independent_semantics.json"
REPORT_PATH = (
    REPO_ROOT
    / "docs"
    / "analysis"
    / "2026-12-09-machine-tv-stage3-reachable-population-measurement.md"
)
EXPECTED_MUMEI_COMMIT = "c60eff314cc2932faf8a34b66422b712e18dbf68"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_stage3_digest_pins_and_verifier_identity() -> None:
    bench_sha = _sha256(BENCH_PATH)
    stage3_sha = _sha256(STAGE3_PATH)
    bench = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
    stage3 = json.loads(STAGE3_PATH.read_text(encoding="utf-8"))
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    # Cross-artifact SHA-256 binding and report digest pins.
    assert stage3["machine_tv_bench_sha256"] == bench_sha
    assert bench_sha in report_text
    assert stage3_sha in report_text

    # Verifier commit pin matches post-mumei#1725 develop HEAD across all artifacts and report.
    assert bench["verifier"]["commit"] == EXPECTED_MUMEI_COMMIT
    assert bench["verifier"]["dirty"] is False
    assert stage3["verifier"]["commit"] == EXPECTED_MUMEI_COMMIT
    assert stage3["verifier"]["dirty"] is False
    assert EXPECTED_MUMEI_COMMIT in report_text
    assert bench["settings"]["model_calls"] == 0


def test_default_disabled_baseline_reproduction_from_raw_cases() -> None:
    bench = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
    cases = bench["cases"]
    assert len(cases) == 71

    # Source contracts and vacuity controls.
    assert sum(c["fixed"]["z3"]["outcome"] == "proven" for c in cases) == 71
    assert sum(c["buggy"]["z3"]["outcome"] == "refuted" for c in cases) == 71
    assert sum(c["vacuity"] == "ok" for c in cases) == 71

    fixed_outcomes = Counter(c["fixed"]["native"]["outcome"] for c in cases)
    buggy_outcomes = Counter(c["buggy"]["native"]["outcome"] for c in cases)

    assert fixed_outcomes == {
        "accepted": 58,
        "source_recheck_refuted": 10,
        "source_outside_profile": 2,
        "inconclusive": 1,
    }
    assert buggy_outcomes == {
        "source_refuted": 69,
        "source_outside_profile": 2,
    }
    assert buggy_outcomes.get("accepted", 0) == 0

    # Summary block matches recomputed counts.
    assert bench["summary"]["native"]["fixed"]["outcomes"]["accepted"] == 58
    assert bench["summary"]["native"]["buggy"]["false_acceptance"] == 0
    assert bench["summary"]["native"]["fixed"]["translation_mismatch"] == 0

    # PY02-D05 remains non-accepted on both variants (Gap B admission gate).
    py02_d05 = [c for c in cases if c["id"] == "PY02-D05"]
    assert len(py02_d05) == 1
    assert py02_d05[0]["fixed"]["native"]["outcome"] == "source_outside_profile"
    assert py02_d05[0]["buggy"]["native"]["outcome"] == "source_outside_profile"


def test_stage3_advisory_and_required_recomputation_from_raw_cases() -> None:
    bench = json.loads(BENCH_PATH.read_text(encoding="utf-8"))
    stage3 = json.loads(STAGE3_PATH.read_text(encoding="utf-8"))
    report_text = REPORT_PATH.read_text(encoding="utf-8")

    accepted_by_id = {
        c["id"]: c["fixed"]["native"]["build_id"]
        for c in bench["cases"]
        if c["fixed"]["native"]["outcome"] == "accepted"
    }
    stage3_cases = stage3["cases"]
    assert len(stage3_cases) == 58
    assert {c["id"]: c["build_id"] for c in stage3_cases} == accepted_by_id

    total_checked = 0
    total_unchecked = 0
    total_mismatches = 0
    checked_forms: Counter[str] = Counter()
    unchecked_reason_occ: Counter[str] = Counter()
    unchecked_reason_cases: Counter[str] = Counter()
    unchecked_by_role: dict[str, Counter[str]] = {
        "target_atom": Counter(),
        "main_entry": Counter(),
        "other_fn": Counter(),
    }
    role_checked_all: Counter[str] = Counter()
    role_total: Counter[str] = Counter()
    store_lift_cases: set[str] = set()

    for case in stage3_cases:
        adv = case["advisory"]
        req = case["required"]

        # Advisory: 0 exit failures, 0 mismatches.
        assert adv["exit"] == 0
        assert adv["mismatch_count"] == 0
        assert adv["status"] == "checked_partial"
        assert "machine_tv_independent_semantics" in adv["checks_not_performed"]

        # Required: fail-closed (exit 3) whenever any unchecked instruction exists.
        assert req["exit"] == 3
        assert req["status"] == "failed_closed"
        assert req.get("stderr", "").strip() != ""

        total_checked += adv["checked_instruction_count"]
        total_unchecked += adv["unchecked_instruction_count"]
        total_mismatches += adv["mismatch_count"]

        case_reasons: set[str] = set()
        for fn_name, fn_data in adv["functions"].items():
            assert fn_data["mismatch_count"] == 0
            assert fn_data["mismatches"] == []
            if fn_name == case["atom"]:
                role = "target_atom"
            elif fn_name == "main":
                role = "main_entry"
            else:
                role = "other_fn"
            role_total[role] += 1
            if fn_data["status"] == "checked_all":
                role_checked_all[role] += 1
            for form, count in fn_data["checked_forms"].items():
                checked_forms[form] += count
            for uf in fn_data["unchecked_forms"]:
                reason = uf["reason"]
                unchecked_reason_occ[reason] += 1
                unchecked_by_role[role][reason] += 1
                case_reasons.add(reason)
                if reason == "store_lift_prohibited":
                    store_lift_cases.add(case["id"])
        for reason in case_reasons:
            unchecked_reason_cases[reason] += 1

    assert total_mismatches == 0
    assert total_checked == 820
    assert total_unchecked == 353
    assert dict(checked_forms) == stage3["summary"]["advisory"]["checked_forms"]
    assert dict(unchecked_reason_occ) == stage3["summary"]["advisory"]["unchecked_reason_occurrences"]
    assert dict(unchecked_reason_cases) == stage3["summary"]["advisory"]["unchecked_reason_cases"]
    assert unchecked_reason_occ == {
        "boundary_model_unavailable": 174,
        "return_shape_outside_reference": 118,
        "outside_covered_families": 36,
        "flag_producer_outside_reference": 15,
        "store_lift_prohibited": 8,
        "stack_argument_outside_reference": 2,
    }
    assert dict(unchecked_by_role["main_entry"]) == {
        "boundary_model_unavailable": 174,
        "return_shape_outside_reference": 58,
    }
    assert dict(unchecked_by_role["other_fn"]) == {}
    assert store_lift_cases == {"PY03-D01", "PY03-D06"}

    # Function-role checked_all totals: 17/58 target atoms, 67/67 __mumei_user_main + helpers, 0/58 main.
    assert role_total == {"target_atom": 58, "main_entry": 58, "other_fn": 67}
    assert role_checked_all == {"target_atom": 17, "other_fn": 67}

    # Report reflects key recomputed figures.
    for expected_snippet in (
        "58/71",
        "95.1%",
        "820 (69.9%)",
        "353 (30.1%)",
        "0/58",
        "17/58",
        "NO-GO",
    ):
        assert expected_snippet in report_text
