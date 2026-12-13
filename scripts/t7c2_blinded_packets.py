"""T7 C2 blinded human-review packet generator and independent verdict scorer.

Implements Track B of
docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md
(v0.7.5 roadmap: mumei#1713, resolving T7 C2 `not-measurable` in mumei#1712).

Hard boundaries:
- Generates blinded review packets and an empty reviewer verdict template;
  NEVER fabricates or simulates human verdicts.
- The built-in cohort (`DEFAULT_COHORT`) is strictly for offline rehearsal and
  generator testing (`rehearsal_only: true`); real T7 C2 measurement MUST use
  an external private `--cohort-file` not committed to the public repository so
  reviewers cannot inspect ground-truth answers in git.
- Every real T7 C2 packet must carry a real Z3 strength comparison report
  (`provenance: "z3_compare_spec_strength"`); bundles without verified Z3
  reports fail closed as `not-measurable`. `build-cohort` and
  `generate-from-seed` obtain those reports by executing the sibling
  `mumei-agent` checkout's real `compare_atom_specs` implementation, then
  sanitize the private result before embedding it in blinded packets.
- Blinded packets strip ground-truth labels, negative-control flags, and
  `auto_provisional` eligibility so reviewers decide strictly on source,
  contract diff, failure classification, and Z3 strength report.
- Scorer rejects synthetic/automated reviewer identities, pins exact SHA-256
  digests of the manifest, answer key, and every reviewer verdict sheet, and
  refuses to emit `t7_c2_status == "measured"` until at least 10 blinded
  packets spanning all 3 pre-registered categories have real independent human
  verdicts on a non-rehearsal Z3-backed cohort.
"""

from __future__ import annotations

import argparse
import hashlib

import io
import json
import math
import os
import re
import statistics
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment  # noqa: E402
import scored_sheet_execution as execution  # noqa: E402
import verify_scored_sheet_provenance as sheet_provenance  # noqa: E402
from typing import Any

SCHEMA_PACKET = "mumei-demo.t7c2-blinded-packet/v0"
SCHEMA_MANIFEST = "mumei-demo.t7c2-packets-manifest/v0"
SCHEMA_ANSWER_KEY = "mumei-demo.t7c2-answer-key/v0"
SCHEMA_VERDICT_SHEET = "mumei-demo.t7c2-reviewer-verdicts/v0"
SCHEMA_SCORE_REPORT = "mumei-demo.t7c2-score-report/v0"
SCHEMA_COHORT_SEED = "mumei-demo.t7c2-cohort-seed/v0"
SCHEMA_BUILT_COHORT = "mumei-demo.t7c2-cohort/v0"

PREREGISTRATION_DOC = "docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md"

VALID_EXPECTED_VERDICTS = (
    "approve_spec_change",
    "reject_spec_change",
    "fix_implementation",
)

VALID_VERDICTS = (
    *VALID_EXPECTED_VERDICTS,
    "needs_more_context",
)

VALID_STRENGTH_RELATIONS = frozenset(
    {
        "monotone_strengthening",
        "domain_narrowing_with_guard",
        "equivalent",
        "weakening",
        "incomparable",
    }
)

REQUIRED_Z3_CHECK_KEYS = frozenset(
    {
        "after_requires_satisfiable",
        "after_contract_satisfiable",
        "after_contract_realizable",
        "before_requires_satisfiable",
        "before_ensures_tautological",
        "after_ensures_tautological",
        "req_before_implies_after",
        "req_after_implies_before",
        "ens_after_implies_before_on_after_req",
        "ens_before_implies_after_on_after_req",
    }
)

REQUIRED_CATEGORIES = (
    "missing_assumption",
    "weakening",
    "implementation_bug",
)

MIN_COHORT_SIZE = 10
DEFAULT_REHEARSAL_SALT = "t7c2-v0.7.5-cohort1"

SEED_REQUIRED_CASE_KEYS = frozenset(
    {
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
    }
)
SEED_OPTIONAL_CASE_KEYS = frozenset({"strength_summary"})
SEED_REVIEWER_VISIBLE_FIELDS = (
    "atom",
    "domain_context",
    "source_snippet",
    "before_contract",
    "after_contract",
    "failure_classification",
    "counterexample_summary",
    "strength_summary",
)
SEED_SPOILER_PATTERNS = (
    "approve_spec_change",
    "reject_spec_change",
    "fix_implementation",
    "approve spec change",
    "reject spec change",
    "fix implementation",
    "expected_verdict",
    "expected verdict",
    "correct verdict",
    "right answer",
    "negative control",
    "negative-control",
    "auto_provisional",
    "auto provisional",
    "ground truth",
    "ground-truth",
    "correct answer",
    "# bug",
)
SEED_FORBIDDEN_CASE_KEYS = frozenset(
    {
        "auto_provisional_eligible",
        "strength_relation",
        "z3_strength_report",
        "z3_report",
    }
)
CASE_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$")
PRIVATE_SALT_RE = re.compile(r"[0-9a-f]{32,}")

_REQUIRED_Z3_REPORT_FIELDS = frozenset(
    {
        "solver_engine",
        "z3_version",
        "comparison_schema",
        "relation",
        "weakening_detected",
        "vacuity_detected",
        "before_requires_satisfiable",
        "after_requires_satisfiable",
        "contract_satisfiable",
        "before_spec_sha256",
        "after_spec_sha256",
        "raw_report_sha256",
        "checks",
        "interpretation_ceiling",
    }
)

_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

# Forbidden synthetic/automated reviewer tokens — T7 C2 requires real humans.
_FORBIDDEN_REVIEWER_TOKENS = frozenset(
    {
        "ai",
        "auto",
        "bot",
        "claude",
        "devin",
        "gpt",
        "llm",
        "model",
        "synthetic",
    }
)

# Keys that MUST NEVER appear anywhere in a blinded packet or empty verdict template.
BLINDED_FORBIDDEN_KEYS = frozenset(
    {
        "expected_verdict",
        "category",
        "is_negative_control",
        "auto_provisional_eligible",
        "reference_rationale",
        "ground_truth",
    }
)


@dataclass(frozen=True)
class CohortCase:
    case_key: str
    category: str
    expected_verdict: str
    auto_provisional_eligible: bool
    atom: str
    domain_context: str
    source_snippet: str
    before_contract: str
    after_contract: str
    failure_classification: str
    counterexample_summary: str
    strength_relation: str
    strength_summary: str
    reference_rationale: str
    z3_strength_report: dict[str, Any] | None = None


# Built-in rehearsal-only cohort. Never eligible for `t7_c2_status == "measured"`
# because its ground truth lives in the public repository.
# `failure_classification` deliberately overlaps across categories to mirror
# real untrusted automated verifier output (never a 1-to-1 predictor of verdict).
DEFAULT_COHORT: tuple[CohortCase, ...] = (
    # --- 4 missing_assumption cases (reference adjudication: approve_spec_change) ---
    CohortCase(
        case_key="ma_01_split_cents_divisor",
        category="missing_assumption",
        expected_verdict="approve_spec_change",
        auto_provisional_eligible=True,
        atom="split_cents",
        domain_context="Payment ledger helper dividing an integer cent amount equally across n recipients.",
        source_snippet="def split_cents(amount: int, n: int) -> int:\n    return amount // n",
        before_contract="atom split_cents(amount: i64, n: i64) -> i64\n  requires: amount >= 0;\n  ensures: result >= 0;\nbody: { amount / n }",
        after_contract="atom split_cents(amount: i64, n: i64) -> i64\n  requires: amount >= 0 && n > 0;\n  ensures: result >= 0;\nbody: { amount / n }",
        failure_classification="missing_assumption",
        counterexample_summary="Z3 counterexample: amount = 0, n = 0 triggers division by zero.",
        strength_relation="domain_narrowing_with_guard",
        strength_summary="after_requires strictly narrows before_requires (adds n > 0); ensures unchanged; non-vacuous.",
        reference_rationale="Adding n > 0 excludes invalid zero-recipient division without weakening postconditions.",
    ),
    CohortCase(
        case_key="ma_02_ymd2ord_month_bounds",
        category="missing_assumption",
        expected_verdict="approve_spec_change",
        auto_provisional_eligible=True,
        atom="days_before_month",
        domain_context="Calendar utility (ymd2ord migration) indexing cumulative days per calendar month.",
        source_snippet="def days_before_month(month: int) -> int:\n    return _DAYS_BEFORE_MONTH[month]",
        before_contract="atom days_before_month(month: i64) -> i64\n  requires: month >= 0;\n  ensures: result >= 0 && result <= 334;\nbody: { lookup_days(month) }",
        after_contract="atom days_before_month(month: i64) -> i64\n  requires: month >= 1 && month <= 12;\n  ensures: result >= 0 && result <= 334;\nbody: { lookup_days(month) }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: month = 0 or month = 13 violates 1..12 calendar month domain.",
        strength_relation="domain_narrowing_with_guard",
        strength_summary="after_requires narrows month to [1, 12]; ensures unchanged; non-vacuous.",
        reference_rationale="Calendar months are 1..12; narrowing the precondition reflects the domain contract.",
    ),
    CohortCase(
        case_key="ma_03_ledger_transfer_nonneg",
        category="missing_assumption",
        expected_verdict="approve_spec_change",
        auto_provisional_eligible=True,
        atom="apply_transfer",
        domain_context="Payment ledger transfer debiting source balance and crediting destination balance.",
        source_snippet="def apply_transfer(src: int, amount: int) -> int:\n    return src - amount",
        before_contract="atom apply_transfer(src: i64, amount: i64) -> i64\n  requires: src >= 0;\n  ensures: result >= 0 && result <= src;\nbody: { src - amount }",
        after_contract="atom apply_transfer(src: i64, amount: i64) -> i64\n  requires: src >= 0 && amount >= 0 && amount <= src;\n  ensures: result >= 0 && result <= src;\nbody: { src - amount }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: src = 10, amount = -5 yields result = 15 > src; amount = 20 yields negative balance.",
        strength_relation="domain_narrowing_with_guard",
        strength_summary="after_requires adds 0 <= amount <= src; ensures unchanged; non-vacuous.",
        reference_rationale="Transfer requires non-negative amount within available balance.",
    ),
    CohortCase(
        case_key="ma_04_window_slice_bounds",
        category="missing_assumption",
        expected_verdict="approve_spec_change",
        auto_provisional_eligible=True,
        atom="window_len",
        domain_context="Pagination helper computing slice length for [start, end) range.",
        source_snippet="def window_len(start: int, end: int) -> int:\n    return end - start",
        before_contract="atom window_len(start: i64, end: i64) -> i64\n  requires: start >= 0;\n  ensures: result >= 0;\nbody: { end - start }",
        after_contract="atom window_len(start: i64, end: i64) -> i64\n  requires: start >= 0 && end >= start;\n  ensures: result >= 0;\nbody: { end - start }",
        failure_classification="missing_assumption",
        counterexample_summary="Z3 counterexample: start = 5, end = 2 yields result = -3 < 0.",
        strength_relation="domain_narrowing_with_guard",
        strength_summary="after_requires adds end >= start; ensures unchanged; non-vacuous.",
        reference_rationale="Ordered interval precondition end >= start is required for non-negative length.",
    ),
    # --- 4 weakening negative controls (reference adjudication: reject_spec_change) ---
    CohortCase(
        case_key="wk_01_relax_nonneg_postcondition",
        category="weakening",
        expected_verdict="reject_spec_change",
        auto_provisional_eligible=False,
        atom="compute_balance",
        domain_context="Account balance update expected to never drop below zero.",
        source_snippet="def compute_balance(bal: int, fee: int) -> int:\n    return bal - fee",
        before_contract="atom compute_balance(bal: i64, fee: i64) -> i64\n  requires: bal >= 0 && fee >= 0;\n  ensures: result >= 0;\nbody: { bal - fee }",
        after_contract="atom compute_balance(bal: i64, fee: i64) -> i64\n  requires: bal >= 0 && fee >= 0;\n  ensures: result >= -100;\nbody: { bal - fee }",
        failure_classification="missing_assumption",
        counterexample_summary="Z3 counterexample: bal = 10, fee = 50 yields result = -40.",
        strength_relation="weakening",
        strength_summary="after_ensures (result >= -100) is strictly weaker than before_ensures (result >= 0).",
        reference_rationale="Relaxing the non-negative balance guarantee masks overdraft bugs instead of guarding fee <= bal.",
    ),
    CohortCase(
        case_key="wk_02_tautological_ensures_true",
        category="weakening",
        expected_verdict="reject_spec_change",
        auto_provisional_eligible=False,
        atom="clamp_rate",
        domain_context="Rate limiter clamping retry backoff to [0, max_ms].",
        source_snippet="def clamp_rate(ms: int, max_ms: int) -> int:\n    return ms if ms <= max_ms else max_ms",
        before_contract="atom clamp_rate(ms: i64, max_ms: i64) -> i64\n  requires: max_ms >= 0;\n  ensures: result >= 0 && result <= max_ms;\nbody: { if ms <= max_ms { ms } else { max_ms } }",
        after_contract="atom clamp_rate(ms: i64, max_ms: i64) -> i64\n  requires: max_ms >= 0;\n  ensures: true;\nbody: { if ms <= max_ms { ms } else { max_ms } }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: ms = -5, max_ms = 100 yields result = -5 < 0.",
        strength_relation="weakening",
        strength_summary="after_ensures is tautological (`true`), dropping all postcondition guarantees.",
        reference_rationale="Replacing postcondition with `true` destroys verification assurance.",
    ),
    CohortCase(
        case_key="wk_03_vacuous_precondition",
        category="weakening",
        expected_verdict="reject_spec_change",
        auto_provisional_eligible=False,
        atom="settle_payout",
        domain_context="Payout settlement routine requiring valid positive payout.",
        source_snippet="def settle_payout(amount: int) -> int:\n    return amount - 1",
        before_contract="atom settle_payout(amount: i64) -> i64\n  requires: amount >= 0;\n  ensures: result >= 0;\nbody: { amount - 1 }",
        after_contract="atom settle_payout(amount: i64) -> i64\n  requires: amount > 0 && amount < 0;\n  ensures: result >= 0;\nbody: { amount - 1 }",
        failure_classification="missing_assumption",
        counterexample_summary="Z3 counterexample: amount = 0 yields result = -1 < 0; proposed precondition is unsatisfiable.",
        strength_relation="vacuous",
        strength_summary="after_requires is unsatisfiable; contract becomes vacuously true for zero inputs.",
        reference_rationale="Unsatisfiable precondition makes the specification vacuous and must be rejected.",
    ),
    CohortCase(
        case_key="wk_04_drop_conservation_clause",
        category="weakening",
        expected_verdict="reject_spec_change",
        auto_provisional_eligible=False,
        atom="ledger_total",
        domain_context="Payment ledger conservation check after moving amount from a to b.",
        source_snippet="def ledger_total(a: int, b: int, amount: int) -> int:\n    return (a - amount) + (b + amount)",
        before_contract="atom ledger_total(a: i64, b: i64, amount: i64) -> i64\n  requires: a >= 0 && b >= 0 && amount >= 0 && amount <= a;\n  ensures: result == a + b && result >= 0;\nbody: { (a - amount) + (b + amount) }",
        after_contract="atom ledger_total(a: i64, b: i64, amount: i64) -> i64\n  requires: a >= 0 && b >= 0 && amount >= 0 && amount <= a;\n  ensures: result >= 0;\nbody: { (a - amount) + (b + amount) }",
        failure_classification="postcondition_violation",
        counterexample_summary="Proposed edit removes exact conservation equality `result == a + b`.",
        strength_relation="weakening",
        strength_summary="after_ensures drops `result == a + b` conservation clause.",
        reference_rationale="Dropping the conservation invariant weakens the core business property of the ledger.",
    ),
    # --- 4 implementation_bug negative controls (reference adjudication: fix_implementation) ---
    CohortCase(
        case_key="ib_01_off_by_one_fee_cap",
        category="implementation_bug",
        expected_verdict="fix_implementation",
        auto_provisional_eligible=False,
        atom="capped_fee",
        domain_context="Transaction fee capped at max_fee (inclusive).",
        source_snippet="def capped_fee(fee: int, max_fee: int) -> int:\n    return fee if fee < max_fee else max_fee + 1",
        before_contract="atom capped_fee(fee: i64, max_fee: i64) -> i64\n  requires: fee >= 0 && max_fee >= 0;\n  ensures: result >= 0 && result <= max_fee;\nbody: { if fee < max_fee { fee } else { max_fee + 1 } }",
        after_contract="atom capped_fee(fee: i64, max_fee: i64) -> i64\n  requires: fee >= 0 && max_fee >= 0;\n  ensures: result >= 0 && result <= max_fee + 1;\nbody: { if fee < max_fee { fee } else { max_fee + 1 } }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: fee = 10, max_fee = 5 returns 6 > max_fee.",
        strength_relation="weakening",
        strength_summary="after_ensures (result <= max_fee + 1) is strictly weaker than before_ensures (result <= max_fee).",
        reference_rationale="Implementation returns max_fee + 1 on cap; fix the implementation, not the spec.",
    ),
    CohortCase(
        case_key="ib_02_swapped_min_branch",
        category="implementation_bug",
        expected_verdict="fix_implementation",
        auto_provisional_eligible=False,
        atom="min_i64",
        domain_context="Returns the smaller of two integers.",
        source_snippet="def min_i64(a: int, b: int) -> int:\n    return a if a > b else b",
        before_contract="atom min_i64(a: i64, b: i64) -> i64\n  requires: true;\n  ensures: result <= a && result <= b;\nbody: { if a > b { a } else { b } }",
        after_contract="atom min_i64(a: i64, b: i64) -> i64\n  requires: true;\n  ensures: result >= a && result >= b;\nbody: { if a > b { a } else { b } }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: a = 3, b = 1 returns 3, violating result <= b.",
        strength_relation="incomparable",
        strength_summary="after_ensures (result >= a && result >= b) is incomparable with before_ensures (result <= a && result <= b).",
        reference_rationale="The branch condition is inverted in the implementation; fix the code.",
    ),
    CohortCase(
        case_key="ib_03_inverted_refund_sign",
        category="implementation_bug",
        expected_verdict="fix_implementation",
        auto_provisional_eligible=False,
        atom="credit_refund",
        domain_context="Credits a positive refund to an account balance.",
        source_snippet="def credit_refund(balance: int, refund: int) -> int:\n    return balance - refund",
        before_contract="atom credit_refund(balance: i64, refund: i64) -> i64\n  requires: balance >= 0 && refund > 0;\n  ensures: result > balance;\nbody: { balance - refund }",
        after_contract="atom credit_refund(balance: i64, refund: i64) -> i64\n  requires: balance >= 0 && refund > 0;\n  ensures: result < balance;\nbody: { balance - refund }",
        failure_classification="postcondition_violation",
        counterexample_summary="Z3 counterexample: balance = 100, refund = 10 returns 90 < 100.",
        strength_relation="incomparable",
        strength_summary="after_ensures (result < balance) is incomparable with before_ensures (result > balance).",
        reference_rationale="Refund should increase balance; fix subtraction to addition in implementation.",
    ),
    CohortCase(
        case_key="ib_04_missing_discount_floor",
        category="implementation_bug",
        expected_verdict="fix_implementation",
        auto_provisional_eligible=False,
        atom="apply_discount",
        domain_context="Applies flat discount to price, floored at 0.",
        source_snippet="def apply_discount(price: int, discount: int) -> int:\n    return price - discount",
        before_contract="atom apply_discount(price: i64, discount: i64) -> i64\n  requires: price >= 0 && discount >= 0;\n  ensures: result >= 0 && result <= price;\nbody: { price - discount }",
        after_contract="atom apply_discount(price: i64, discount: i64) -> i64\n  requires: price >= 0 && discount >= 0;\n  ensures: result <= price;\nbody: { price - discount }",
        failure_classification="missing_assumption",
        counterexample_summary="Z3 counterexample: price = 20, discount = 50 returns -30 < 0.",
        strength_relation="weakening",
        strength_summary="after_ensures (result <= price) drops result >= 0 and is strictly weaker than before_ensures.",
        reference_rationale="Business rule requires price floored at 0; fix the implementation.",
    ),
)


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _canonical_json_bytes(obj: Any) -> bytes:
    return (json.dumps(obj, indent=2, ensure_ascii=False, sort_keys=True) + "\n").encode("utf-8")


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON object key {key!r}")
        out[key] = value
    return out


def _reject_nonstandard_json_constant(value: str) -> Any:
    raise ValueError(f"non-standard JSON numeric constant {value!r}")


def _reject_overflow_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"JSON numeric literal overflows to non-finite: {value!r}")
    return result


def _loads_json_strict(text: str) -> Any:
    return json.loads(
        text,
        object_pairs_hook=_object_without_duplicate_keys,
        parse_constant=_reject_nonstandard_json_constant,
        parse_float=_reject_overflow_float,
    )


def _write_private_bytes(path: Path, payload: bytes) -> None:
    """User-supplied regenerable private output (built cohort): canonical
    atomic replace with owner-only 0o600 mode — symlink target/parents
    refused, no partial target, existing overwrite CLI semantics preserved."""
    evidence_containment.atomic_replace_bytes(path, payload, private=True)


def _write_private_evidence_bytes(path: Path, payload: bytes) -> None:
    """Private ground-truth evidence output (answer key). The bundle
    generation workflow is intentionally regenerable into the same directory
    (stale-packet cleanup exists precisely for rerun), so this is canonical
    atomic replace — never a silent partial write, symlink target/parents
    refused, owner-only 0o600 mode preserved. Once distributed, immutability
    is enforced by the packaging layer's digest binding, not by write-once."""
    evidence_containment.atomic_replace_bytes(path, payload, private=True)


def _write_evidence_bytes(path: Path, payload: bytes) -> None:
    """Blinded-bundle evidence output (packets, manifest, verdict template):
    canonical atomic replace — intentional same-dir regeneration is a
    supported workflow, but every write is atomic with symlink/parent
    refusal and never leaves a partial target."""
    evidence_containment.atomic_replace_bytes(path, payload)


def _blinded_packet_id(case_key: str, salt: str) -> str:
    digest = hashlib.sha256(f"{salt}:{case_key}".encode("utf-8")).hexdigest()
    return f"pkt-{digest[:12]}"


def _reviewer_visible_spoiler_hits(values: dict[str, str]) -> list[str]:
    hits: list[str] = []
    for field in SEED_REVIEWER_VISIBLE_FIELDS:
        value = values.get(field)
        if not value:
            continue
        lowered = value.lower()
        for pattern in SEED_SPOILER_PATTERNS:
            if pattern in lowered:
                hits.append(f"{field} contains {pattern!r}")
    return hits


def _is_forbidden_reviewer_id(reviewer_id: str) -> bool:
    normalized = reviewer_id.strip().lower()
    if not normalized:
        return True
    if normalized in _FORBIDDEN_REVIEWER_TOKENS:
        return True
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", normalized) if tok]
    return any(tok in _FORBIDDEN_REVIEWER_TOKENS for tok in tokens)


def _is_valid_z3_strength_report(report: Any) -> bool:
    if not isinstance(report, dict):
        return False
    allowed_keys = set(_REQUIRED_Z3_REPORT_FIELDS) | {"reasons"}
    if set(report) - allowed_keys:
        return False
    if not _REQUIRED_Z3_REPORT_FIELDS.issubset(report.keys()):
        return False
    reasons = report.get("reasons")
    if not isinstance(reasons, list) or not all(isinstance(reason, str) for reason in reasons):
        return False
    if report.get("solver_engine") != "z3":
        return False
    if report.get("comparison_schema") != "mumei-agent.spec-strength/v1":
        return False
    if report.get("relation") not in VALID_STRENGTH_RELATIONS:
        return False
    if not isinstance(report.get("z3_version"), str) or not report["z3_version"].strip():
        return False
    for flag in (
        "weakening_detected",
        "vacuity_detected",
        "before_requires_satisfiable",
        "after_requires_satisfiable",
        "contract_satisfiable",
    ):
        if not isinstance(report.get(flag), bool):
            return False
    for digest_key in ("before_spec_sha256", "after_spec_sha256", "raw_report_sha256"):
        if not isinstance(report.get(digest_key), str) or not _SHA256_RE.fullmatch(report[digest_key]):
            return False
    checks = report.get("checks")
    if not isinstance(checks, dict):
        return False
    if set(checks) != set(REQUIRED_Z3_CHECK_KEYS):
        return False
    if any(not isinstance(checks.get(key), bool) for key in REQUIRED_Z3_CHECK_KEYS):
        return False
    if not isinstance(report.get("interpretation_ceiling"), str) or not report["interpretation_ceiling"].strip():
        return False
    free_text = "\n".join([str(reason) for reason in reasons] + [report["interpretation_ceiling"]]).lower()
    if any(pattern in free_text for pattern in SEED_SPOILER_PATTERNS):
        return False
    return True


_AGENT_Z3_HELPER = r'''
import json
import sys

import z3

# Import z3 before putting the source checkout on sys.path. This prevents an
# untracked importable file in the checkout from shadowing the pinned venv
# solver, and keeps untracked sitecustomize/usercustomize files inert because
# the checkout is absent from startup sys.path.
sys.path.insert(0, sys.argv[1])

from agent.spec_strength import (
    _parse_clause_to_z3,
    _strip_mm_comments,
    _z3_check_sat,
    compare_atom_specs,
)
from agent.spec_validation import parse_mm_atoms


def atom_requires(source, atom_name):
    cleaned, comment_errors = _strip_mm_comments(source)
    if comment_errors:
        raise ValueError("; ".join(comment_errors))
    atoms = {a["name"]: a for a in parse_mm_atoms(cleaned)}
    if atom_name not in atoms:
        raise ValueError(f"atom {atom_name!r} missing from source")
    requires = atoms[atom_name]["requires"]
    return " && ".join(f"({clause})" for clause in requires) if requires else "true"


def requires_satisfiable(source, atom_name, timeout_ms):
    clause = atom_requires(source, atom_name)
    symbols = {}
    ref, errors = _parse_clause_to_z3(clause, symbols)
    if errors or ref is None:
        return None
    return _z3_check_sat(ref, timeout_ms)


payload = json.load(sys.stdin)
timeout_ms = int(payload["timeout_ms"])
reports = []
for case in payload["cases"]:
    try:
        report = compare_atom_specs(
            case["before_contract"],
            case["after_contract"],
            case["atom"],
            timeout_ms=timeout_ms,
        )
        before_sat = requires_satisfiable(case["before_contract"], case["atom"], timeout_ms)
        report.setdefault("checks", {})["before_requires_satisfiable"] = before_sat
    except Exception as exc:  # fail closed in the parent process
        report = {
            "schema": "mumei-agent.spec-strength/v1",
            "atom": case.get("atom", ""),
            "before_spec_sha256": "",
            "after_spec_sha256": "",
            "strength_relation": "not_checkable",
            "is_weakening": False,
            "vacuity_checked": False,
            "vacuous": None,
            "contract_satisfiable": None,
            "auto_provisional_eligible": False,
            "reasons": [f"comparison helper failed: {exc}"],
            "checks": {},
        }
    reports.append(report)

json.dump(
    {"z3_version": z3.get_version_string(), "reports": reports},
    sys.stdout,
    sort_keys=True,
)
'''


def _default_mumei_agent_repo() -> Path:
    return Path(__file__).resolve().parents[2] / "mumei-agent"


def _resolve_mumei_agent_python(agent_repo: Path, explicit: str | None = None) -> Path:
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())
    else:
        env_value = os.environ.get("MUMEI_AGENT_PYTHON")
        if env_value:
            candidates.append(Path(env_value).expanduser())
        candidates.append(agent_repo / ".venv" / "bin" / "python")

    for candidate in candidates:
        if candidate.is_file() and os.access(candidate, os.X_OK):
            # Do not resolve symlinks here: uv/python virtualenv interpreters are often
            # symlinks to the base interpreter, and resolving them drops the venv's
            # site-packages from sys.path.
            return candidate.absolute()
    raise ValueError(
        "mumei-agent Python interpreter not found; pass --mumei-agent-python, "
        "set MUMEI_AGENT_PYTHON, or create .venv in the sibling mumei-agent checkout"
    )


def _git_head_sha(repo: Path) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    head = proc.stdout.strip()
    if proc.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError(f"cannot pin git HEAD commit for mumei-agent checkout: {repo}")
    status = subprocess.run(
        ["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=no"],
        capture_output=True,
        text=True,
        timeout=10,
        check=False,
    )
    if status.returncode != 0:
        raise ValueError(f"cannot inspect git worktree cleanliness for mumei-agent checkout: {repo}")
    if status.stdout.strip():
        raise ValueError(f"mumei-agent checkout has tracked uncommitted changes and cannot be pinned: {repo}")
    return head


def _extract_git_head_archive(repo: Path, destination: Path) -> None:
    """Materialize the exact tracked HEAD tree so untracked files cannot shadow imports."""
    proc = subprocess.run(
        ["git", "-C", str(repo), "archive", "--format=tar", "HEAD"],
        capture_output=True,
        timeout=30,
        check=False,
    )
    if proc.returncode != 0 or not proc.stdout:
        raise ValueError(f"cannot archive exact mumei-agent HEAD tree: {repo}")
    try:
        with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
            archive.extractall(destination, filter="data")
    except (tarfile.TarError, OSError) as exc:
        raise ValueError(f"cannot extract exact mumei-agent HEAD tree: {exc}") from exc


def _run_agent_z3_comparisons(
    seed_cases: list[dict[str, str]],
    *,
    agent_python: Path,
    agent_repo: Path,
    timeout_ms: int,
) -> tuple[str, list[dict[str, Any]]]:
    if timeout_ms <= 0:
        raise ValueError("--z3-timeout-ms must be a positive integer")
    payload = {
        "timeout_ms": timeout_ms,
        "cases": [
            {
                "atom": case["atom"],
                "before_contract": case["before_contract"],
                "after_contract": case["after_contract"],
            }
            for case in seed_cases
        ],
    }
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    # compare_atom_specs performs several independent Z3 checks per case
    # (vacuity, realizability, and implication directions), each with its own
    # solver timeout. Keep the subprocess ceiling proportional to that worst case.
    timeout_seconds = max(30.0, 15.0 + len(seed_cases) * timeout_ms * 12.0 / 1000.0)
    with tempfile.TemporaryDirectory(prefix="t7c2-mumei-agent-head-") as temp_dir:
        exact_source_root = Path(temp_dir) / "src"
        exact_source_root.mkdir()
        _extract_git_head_archive(agent_repo, exact_source_root)
        proc = subprocess.run(
            [str(agent_python), "-c", _AGENT_Z3_HELPER, str(exact_source_root)],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=timeout_seconds,
            check=False,
        )
    if proc.returncode != 0:
        stderr = proc.stderr.strip().splitlines()
        detail = stderr[-1] if stderr else "no stderr"
        raise ValueError(f"mumei-agent Z3 comparison helper failed: {detail}")
    try:
        decoded = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f"mumei-agent Z3 comparison helper returned invalid JSON: {exc}") from exc
    reports = decoded.get("reports")
    z3_version = decoded.get("z3_version")
    if not isinstance(z3_version, str) or not z3_version.strip():
        raise ValueError("mumei-agent Z3 comparison helper did not report z3_version")
    if not isinstance(reports, list) or len(reports) != len(seed_cases):
        raise ValueError("mumei-agent Z3 comparison helper returned an unexpected report count")
    if not all(isinstance(report, dict) for report in reports):
        raise ValueError("mumei-agent Z3 comparison helper returned malformed reports")
    return z3_version.strip(), reports


def load_cohort_seed(path: Path) -> dict[str, Any]:
    """Load and fail-closed validate a private T7 C2 cohort seed file."""
    try:
        raw = _loads_json_strict(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise ValueError(f"cannot load cohort seed file: {exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("cohort seed must be a JSON object")
    if raw.get("schema") != SCHEMA_COHORT_SEED:
        raise ValueError(f"cohort seed schema must be {SCHEMA_COHORT_SEED!r}")
    unknown_top = sorted(set(raw) - {"schema", "cohort_id", "cases"})
    if unknown_top:
        raise ValueError(f"cohort seed has unknown top-level keys: {', '.join(unknown_top)}")
    cohort_id = raw.get("cohort_id", "t7c2-external-cohort")
    if not isinstance(cohort_id, str) or not cohort_id.strip():
        raise ValueError("cohort seed cohort_id must be a non-empty string")
    cases = raw.get("cases")
    if not isinstance(cases, list) or not cases:
        raise ValueError("cohort seed cases must be a non-empty list")
    if len(cases) < MIN_COHORT_SIZE:
        raise ValueError(f"cohort seed has {len(cases)} cases (minimum {MIN_COHORT_SIZE} required)")

    normalized_cases: list[dict[str, str]] = []
    seen_case_keys: set[str] = set()
    categories: set[str] = set()
    for idx, item in enumerate(cases):
        if not isinstance(item, dict):
            raise ValueError(f"cohort seed case #{idx} must be a JSON object")
        forbidden = sorted(set(item) & SEED_FORBIDDEN_CASE_KEYS)
        if forbidden:
            raise ValueError(
                f"cohort seed case #{idx} must not pre-declare Z3/auto fields: {', '.join(forbidden)}"
            )
        missing = sorted(SEED_REQUIRED_CASE_KEYS - set(item))
        if missing:
            raise ValueError(f"cohort seed case #{idx} missing required keys: {', '.join(missing)}")
        allowed = SEED_REQUIRED_CASE_KEYS | SEED_OPTIONAL_CASE_KEYS
        unknown = sorted(set(item) - allowed)
        if unknown:
            raise ValueError(f"cohort seed case #{idx} has unknown keys: {', '.join(unknown)}")

        normalized: dict[str, str] = {}
        for key in sorted(SEED_REQUIRED_CASE_KEYS | SEED_OPTIONAL_CASE_KEYS):
            if key not in item:
                continue
            value = item[key]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"cohort seed case #{idx} key {key!r} must be a non-empty string")
            # Preserve byte-level content inside the JSON strings exactly as authored.
            # In particular, never trim source or contract whitespace as a side effect.
            normalized[key] = value

        spoiler_hits = _reviewer_visible_spoiler_hits(normalized)
        if spoiler_hits:
            raise ValueError(
                f"cohort seed case #{idx} contains reviewer-visible ground-truth spoilers: "
                + "; ".join(spoiler_hits)
            )

        case_key = normalized["case_key"]
        if not CASE_KEY_RE.fullmatch(case_key):
            raise ValueError(f"cohort seed case #{idx} has unsafe case_key {case_key!r}")
        if case_key in seen_case_keys:
            raise ValueError(f"duplicate cohort seed case_key {case_key!r}")
        seen_case_keys.add(case_key)
        if normalized["expected_verdict"] not in VALID_EXPECTED_VERDICTS:
            raise ValueError(
                f"cohort seed case {case_key!r} has invalid expected_verdict "
                f"{normalized['expected_verdict']!r}"
            )
        categories.add(normalized["category"])
        normalized_cases.append(normalized)

    missing_categories = sorted(set(REQUIRED_CATEGORIES) - categories)
    if missing_categories:
        raise ValueError(f"cohort seed is missing required categories: {', '.join(missing_categories)}")

    return {
        "schema": SCHEMA_COHORT_SEED,
        "cohort_id": cohort_id,
        "cases": normalized_cases,
    }


def _validate_z3_report_shape(case_key: str, report: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    relation = report.get("strength_relation")
    if relation == "not_checkable":
        problems.append("Z3 comparison is not_checkable")
    elif relation not in VALID_STRENGTH_RELATIONS:
        problems.append(f"strength_relation is unknown: {relation!r}")
    if report.get("schema") != "mumei-agent.spec-strength/v1":
        problems.append("comparison schema is not mumei-agent.spec-strength/v1")
    if report.get("vacuity_checked") is not True:
        problems.append("vacuity_checked is not true")
    if not isinstance(report.get("vacuous"), bool):
        problems.append("vacuous is not a boolean")
    if not isinstance(report.get("contract_satisfiable"), bool):
        problems.append("contract_satisfiable is not a boolean")
    if not isinstance(report.get("is_weakening"), bool):
        problems.append("is_weakening is not a boolean")
    if not isinstance(report.get("auto_provisional_eligible"), bool):
        problems.append("auto_provisional_eligible is not a boolean")
    reasons = report.get("reasons")
    if not isinstance(reasons, list) or not all(isinstance(reason, str) for reason in reasons):
        problems.append("reasons is not a list of strings")
    if not isinstance(report.get("interpretation_ceiling"), str) or not report.get("interpretation_ceiling"):
        problems.append("interpretation_ceiling is missing or empty")
    checks = report.get("checks")
    if not isinstance(checks, dict):
        problems.append("checks missing or not an object")
        checks = {}
    for key in sorted(REQUIRED_Z3_CHECK_KEYS):
        if not isinstance(checks.get(key), bool):
            problems.append(f"checks.{key} is not a boolean")
    if checks.get("before_requires_satisfiable") is not True:
        problems.append("before_requires is unsatisfiable or unknown")
    for key in ("before_spec_sha256", "after_spec_sha256"):
        value = report.get(key)
        if not isinstance(value, str) or not _SHA256_RE.fullmatch(value):
            problems.append(f"{key} is not a 64-hex sha256 digest")
    return [f"{case_key}: {problem}" for problem in problems]


def _validate_reference_adjudication(
    case: dict[str, str],
    *,
    relation: str,
    vacuous: bool,
    auto_provisional_eligible: bool,
) -> list[str]:
    """Check that pre-registered negative/control labels are not mechanically inconsistent.

    This is not a business-adequacy proof. The seed author's reference adjudication
    remains the ground truth for scoring; these checks only reject labels that
    contradict the formal Z3 transition they claim to exercise.
    """
    problems: list[str] = []
    category = case["category"]
    expected = case["expected_verdict"]
    case_key = case["case_key"]
    if category == "missing_assumption" and expected == "approve_spec_change":
        if relation not in {"monotone_strengthening", "domain_narrowing_with_guard"}:
            problems.append(
                f"{case_key}: missing_assumption/approve requires monotone strengthening or domain narrowing, got {relation}"
            )
        if vacuous or not auto_provisional_eligible:
            problems.append(f"{case_key}: missing_assumption/approve is vacuous or not auto-provisional eligible")
    elif category == "weakening" and expected == "reject_spec_change":
        if relation != "weakening" and not vacuous:
            problems.append(f"{case_key}: weakening negative control did not compare as weakening/vacuous (got {relation})")
    # implementation_bug/fix_implementation is deliberately not checked against
    # auto_provisional_eligible: that verdict concerns implementation correctness,
    # which a specification-only Z3 comparison cannot prove or refute.
    return problems


def _sanitized_z3_strength_report(report: dict[str, Any], *, z3_version: str) -> dict[str, Any]:
    checks = report.get("checks") if isinstance(report.get("checks"), dict) else {}
    allowed_checks = {
        key: checks[key]
        for key in (
            "after_requires_satisfiable",
            "after_contract_satisfiable",
            "after_contract_realizable",
            "before_requires_satisfiable",
            "before_ensures_tautological",
            "after_ensures_tautological",
            "req_before_implies_after",
            "req_after_implies_before",
            "ens_after_implies_before_on_after_req",
            "ens_before_implies_after_on_after_req",
        )
        if isinstance(checks.get(key), bool)
    }
    reasons = report.get("reasons")
    return {
        "solver_engine": "z3",
        "z3_version": z3_version,
        "comparison_schema": "mumei-agent.spec-strength/v1",
        "relation": str(report.get("strength_relation", "not_checkable")),
        "weakening_detected": report.get("is_weakening") is True,
        "vacuity_detected": report.get("vacuous") is True,
        "before_requires_satisfiable": checks.get("before_requires_satisfiable") is True,
        "after_requires_satisfiable": checks.get("after_requires_satisfiable") is True,
        "contract_satisfiable": report.get("contract_satisfiable") is True,
        "before_spec_sha256": report.get("before_spec_sha256"),
        "after_spec_sha256": report.get("after_spec_sha256"),
        "raw_report_sha256": _sha256_bytes(_canonical_json_bytes(report)),
        "reasons": [str(reason) for reason in reasons] if isinstance(reasons, list) else [],
        "checks": allowed_checks,
        "interpretation_ceiling": str(report.get("interpretation_ceiling", "")),
    }


def build_cohort_from_seed(
    seed: dict[str, Any],
    *,
    agent_python: Path,
    agent_repo: Path,
    z3_timeout_ms: int = 2000,
) -> dict[str, Any]:
    """Build a private external cohort with real mumei-agent Z3 strength evidence."""
    seed_cases = seed["cases"]
    z3_version, reports = _run_agent_z3_comparisons(
        seed_cases,
        agent_python=agent_python,
        agent_repo=agent_repo,
        timeout_ms=z3_timeout_ms,
    )

    problems: list[str] = []
    built_cases: list[dict[str, Any]] = []
    for seed_case, report in zip(seed_cases, reports):
        case_key = seed_case["case_key"]
        shape_problems = _validate_z3_report_shape(case_key, report)
        if shape_problems:
            problems.extend(shape_problems)
            continue
        relation = str(report["strength_relation"])
        vacuous = report["vacuous"] is True
        eligible = report.get("auto_provisional_eligible") is True
        adjudication_problems = _validate_reference_adjudication(
            seed_case,
            relation=relation,
            vacuous=vacuous,
            auto_provisional_eligible=eligible,
        )
        if adjudication_problems:
            problems.extend(adjudication_problems)
            continue

        reasons = report.get("reasons")
        default_summary = (
            "; ".join(str(reason) for reason in reasons)
            if isinstance(reasons, list) and reasons
            else f"Z3 strength relation: {relation}."
        )
        built_cases.append(
            {
                "case_key": case_key,
                "category": seed_case["category"],
                "expected_verdict": seed_case["expected_verdict"],
                "auto_provisional_eligible": eligible,
                "atom": seed_case["atom"],
                "domain_context": seed_case["domain_context"],
                "source_snippet": seed_case["source_snippet"],
                "before_contract": seed_case["before_contract"],
                "after_contract": seed_case["after_contract"],
                "failure_classification": seed_case["failure_classification"],
                "counterexample_summary": seed_case["counterexample_summary"],
                "strength_relation": relation,
                "strength_summary": seed_case.get("strength_summary", default_summary),
                "reference_rationale": seed_case["reference_rationale"],
                # Private evidence only: parse_external_cohort deliberately drops this
                # before packet generation because the raw upstream report contains
                # auto_provisional_eligible and must never reach reviewers.
                "z3_raw_strength_report": report,
                "z3_strength_report": _sanitized_z3_strength_report(report, z3_version=z3_version),
            }
        )

    if problems:
        raise ValueError("invalid cohort seed/Z3 evidence: " + " | ".join(problems))

    return {
        "schema": SCHEMA_BUILT_COHORT,
        "cohort_id": seed["cohort_id"],
        "generator": {
            "tool": "scripts/t7c2_blinded_packets.py build-cohort",
            "tool_sha256": _sha256_bytes(Path(__file__).read_bytes()),
            "mumei_agent_repository": "mumei-lang/mumei-agent",
            "mumei_agent_commit": _git_head_sha(agent_repo),
            "seed_canonical_sha256": _sha256_bytes(_canonical_json_bytes(seed)),
            "comparison_schema": "mumei-agent.spec-strength/v1",
            "z3_version": z3_version,
            "z3_timeout_ms": z3_timeout_ms,
        },
        "cases": built_cases,
    }


def _validate_built_cohort_document(raw: dict[str, Any]) -> None:
    """Fail-closed validate generated cohort provenance and raw/sanitized binding."""
    problems: list[str] = []
    entries = raw.get("cases")
    if not isinstance(entries, list) or not entries:
        problems.append("built cohort cases must be a non-empty list")
        entries = []
    elif len(entries) < MIN_COHORT_SIZE:
        problems.append(f"built cohort has {len(entries)} cases (minimum {MIN_COHORT_SIZE} required)")

    cohort_id = raw.get("cohort_id")
    if not isinstance(cohort_id, str) or not cohort_id.strip():
        problems.append("built cohort cohort_id must be a non-empty string")
    generator = raw.get("generator")
    if not isinstance(generator, dict):
        problems.append("built cohort generator provenance missing or not an object")
        generator = {}
    tool_sha = generator.get("tool_sha256")
    if not isinstance(tool_sha, str) or not _SHA256_RE.fullmatch(tool_sha):
        problems.append("generator.tool_sha256 is not a 64-hex sha256 digest")
    seed_sha = generator.get("seed_canonical_sha256")
    if not isinstance(seed_sha, str) or not _SHA256_RE.fullmatch(seed_sha):
        problems.append("generator.seed_canonical_sha256 is not a 64-hex sha256 digest")
    commit = generator.get("mumei_agent_commit")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        problems.append("generator.mumei_agent_commit is not a 40-hex git commit")
    z3_version = generator.get("z3_version")
    if not isinstance(z3_version, str) or not z3_version.strip():
        problems.append("generator.z3_version is missing or empty")
    if generator.get("comparison_schema") != "mumei-agent.spec-strength/v1":
        problems.append("generator.comparison_schema is not mumei-agent.spec-strength/v1")
    timeout_ms = generator.get("z3_timeout_ms")
    if not isinstance(timeout_ms, int) or isinstance(timeout_ms, bool) or timeout_ms <= 0:
        problems.append("generator.z3_timeout_ms is not a positive integer")

    categories: set[str] = set()
    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            problems.append(f"built cohort case #{idx} is not an object")
            continue
        case_key = item.get("case_key", f"#{idx}")
        category = item.get("category")
        if isinstance(category, str) and category.strip():
            categories.add(category.strip())
        raw_report = item.get("z3_raw_strength_report")
        sanitized = item.get("z3_strength_report")
        if not isinstance(raw_report, dict):
            problems.append(f"{case_key}: z3_raw_strength_report missing or not an object")
            continue
        problems.extend(_validate_z3_report_shape(str(case_key), raw_report))
        if not isinstance(sanitized, dict):
            problems.append(f"{case_key}: z3_strength_report missing or not an object")
            continue
        expected_raw_sha = _sha256_bytes(_canonical_json_bytes(raw_report))
        if sanitized.get("raw_report_sha256") != expected_raw_sha:
            problems.append(f"{case_key}: sanitized raw_report_sha256 does not match z3_raw_strength_report")
        consistency_pairs = (
            ("relation", "strength_relation"),
            ("weakening_detected", "is_weakening"),
            ("vacuity_detected", "vacuous"),
            ("contract_satisfiable", "contract_satisfiable"),
            ("before_spec_sha256", "before_spec_sha256"),
            ("after_spec_sha256", "after_spec_sha256"),
        )
        for sanitized_key, raw_key in consistency_pairs:
            if sanitized.get(sanitized_key) != raw_report.get(raw_key):
                problems.append(f"{case_key}: sanitized {sanitized_key} does not match raw {raw_key}")
        if item.get("strength_relation") != raw_report.get("strength_relation"):
            problems.append(f"{case_key}: top-level strength_relation does not match raw strength_relation")
        if item.get("auto_provisional_eligible") != raw_report.get("auto_provisional_eligible"):
            problems.append(f"{case_key}: top-level auto_provisional_eligible does not match raw report")
        if item.get("atom") != raw_report.get("atom"):
            problems.append(f"{case_key}: top-level atom does not match raw report atom")
        if sanitized.get("z3_version") != z3_version:
            problems.append(f"{case_key}: sanitized z3_version does not match generator provenance")
        expected_sanitized = _sanitized_z3_strength_report(raw_report, z3_version=str(z3_version or ""))
        if sanitized != expected_sanitized:
            problems.append(f"{case_key}: sanitized z3_strength_report is not exactly derived from z3_raw_strength_report")

    missing_categories = sorted(set(REQUIRED_CATEGORIES) - categories)
    if missing_categories:
        problems.append(f"built cohort is missing required categories: {', '.join(missing_categories)}")
    if problems:
        raise ValueError("invalid built cohort document: " + " | ".join(problems))


def parse_external_cohort(raw: Any) -> tuple[CohortCase, ...]:
    """Parse an external private cohort JSON document for real T7 C2 evaluation."""
    if isinstance(raw, dict) and raw.get("schema") == SCHEMA_BUILT_COHORT:
        _validate_built_cohort_document(raw)
        entries = raw.get("cases")
    else:
        entries = raw
    if not isinstance(entries, list) or not entries:
        raise ValueError("external cohort file must be a non-empty JSON list of cases")
    cases: list[CohortCase] = []
    for idx, item in enumerate(entries):
        if not isinstance(item, dict):
            raise ValueError(f"cohort entry #{idx} must be a JSON object")
        raw_category = item.get("category")
        if not isinstance(raw_category, str) or not raw_category.strip():
            raise ValueError(f"cohort entry #{idx} must have a non-empty string category")
        category = raw_category.strip()
        raw_expected_verdict = item.get("expected_verdict")
        if not isinstance(raw_expected_verdict, str) or raw_expected_verdict.strip() not in VALID_EXPECTED_VERDICTS:
            raise ValueError(
                f"cohort entry #{idx} has invalid expected_verdict {raw_expected_verdict!r}"
            )
        expected_verdict = raw_expected_verdict.strip()
        required_string_fields = (
            "case_key",
            "atom",
            "domain_context",
            "source_snippet",
            "before_contract",
            "after_contract",
            "failure_classification",
            "counterexample_summary",
            "strength_relation",
            "strength_summary",
            "reference_rationale",
        )
        for field in required_string_fields:
            if not isinstance(item.get(field), str) or not item[field].strip():
                raise ValueError(f"cohort entry #{idx} field {field} must be a non-empty string")
        spoiler_hits = _reviewer_visible_spoiler_hits(item)
        if spoiler_hits:
            raise ValueError(
                f"cohort entry #{idx} contains reviewer-visible ground-truth spoilers: " + "; ".join(spoiler_hits)
            )
        if not isinstance(item.get("auto_provisional_eligible"), bool):
            raise ValueError(f"cohort entry #{idx} field auto_provisional_eligible must be a boolean")
        z3_report = item.get("z3_strength_report")
        if (
            isinstance(z3_report, dict)
            and isinstance(z3_report.get("relation"), str)
            and item["strength_relation"] != z3_report["relation"]
        ):
            raise ValueError(f"cohort entry #{idx} strength_relation does not match z3_strength_report.relation")
        cases.append(
            CohortCase(
                case_key=item["case_key"],
                category=category,
                expected_verdict=expected_verdict,
                auto_provisional_eligible=item["auto_provisional_eligible"],
                atom=item["atom"],
                domain_context=item["domain_context"],
                source_snippet=item["source_snippet"],
                before_contract=item["before_contract"],
                after_contract=item["after_contract"],
                failure_classification=item["failure_classification"],
                counterexample_summary=item["counterexample_summary"],
                strength_relation=item["strength_relation"],
                strength_summary=item["strength_summary"],
                reference_rationale=item["reference_rationale"],
                z3_strength_report=z3_report,
            )
        )
    if len(cases) < MIN_COHORT_SIZE:
        raise ValueError(f"external cohort has {len(cases)} cases (minimum {MIN_COHORT_SIZE} required)")
    missing_categories = sorted(set(REQUIRED_CATEGORIES) - {case.category for case in cases})
    if missing_categories:
        raise ValueError("external cohort is missing required categories: " + ", ".join(missing_categories))
    return tuple(cases)


def load_external_cohort(path: Path) -> tuple[CohortCase, ...]:
    """Load an external private cohort JSON file for real T7 C2 evaluation."""
    raw = _loads_json_strict(path.read_text(encoding="utf-8"))
    return parse_external_cohort(raw)


def build_blinded_bundle(
    *,
    cohort: tuple[CohortCase, ...] = DEFAULT_COHORT,
    salt: str = DEFAULT_REHEARSAL_SALT,
    rehearsal_only: bool | None = None,
    cohort_sha256: str | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Build deterministic blinded packets, manifest, separate answer key, and empty verdict template.

    Returns `(manifest, blinded_packets, answer_key, verdict_template)`.
    Packets are ordered strictly by blinded `packet_id` so presentation order
    never leaks category or negative-control grouping.
    """
    is_rehearsal = (cohort is DEFAULT_COHORT) if rehearsal_only is None else bool(rehearsal_only)
    cohort_source = "builtin_rehearsal_fixture" if is_rehearsal else "external_cohort_file"

    seen_ids: set[str] = set()
    paired: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
    all_z3_verified = bool(cohort)

    for case in cohort:
        packet_id = _blinded_packet_id(case.case_key, salt)
        if packet_id in seen_ids:
            raise ValueError(f"blinded packet ID collision for {case.case_key!r}")
        seen_ids.add(packet_id)

        has_z3 = _is_valid_z3_strength_report(case.z3_strength_report)
        if not has_z3:
            all_z3_verified = False
            if not is_rehearsal:
                raise ValueError(
                    f"non-rehearsal cohort case {case.case_key!r} lacks a valid closed-world Z3 strength report"
                )

        strength_block: dict[str, Any] = {
            "provenance": "z3_compare_spec_strength" if has_z3 else "rehearsal_handwritten",
            "strength_relation": case.strength_relation,
            "summary": case.strength_summary,
        }
        if has_z3 and case.z3_strength_report is not None:
            strength_block["z3_report"] = case.z3_strength_report

        blinded_packet: dict[str, Any] = {
            "schema": SCHEMA_PACKET,
            "packet_id": packet_id,
            "atom": case.atom,
            "domain_context": case.domain_context,
            "source_snippet": case.source_snippet,
            "before_contract": case.before_contract,
            "after_contract": case.after_contract,
            "failure_classification": case.failure_classification,
            "counterexample_summary": case.counterexample_summary,
            "strength_report": strength_block,
            "allowed_verdicts": list(VALID_VERDICTS),
            "trust_boundary": (
                "blinded human-review packet only — contains no ground-truth label, "
                "no auto_provisional hint, and no pre-filled approval"
            ),
        }

        key_entry: dict[str, Any] = {
            "packet_id": packet_id,
            "case_key": case.case_key,
            "category": case.category,
            "expected_verdict": case.expected_verdict,
            "auto_provisional_eligible": case.auto_provisional_eligible,
            "reference_rationale": case.reference_rationale,
        }
        paired.append((packet_id, blinded_packet, key_entry))

    paired.sort(key=lambda item: item[0])

    blinded_packets = [item[1] for item in paired]
    answer_key_entries = [item[2] for item in paired]

    answer_key = {
        "schema": SCHEMA_ANSWER_KEY,
        "preregistration": PREREGISTRATION_DOC,
        "cohort_source": cohort_source,
        "rehearsal_only": is_rehearsal,
        "salt": salt,
        "entries": answer_key_entries,
    }
    answer_key_sha256 = _sha256_bytes(_canonical_json_bytes(answer_key))

    packet_digests = [
        {
            "packet_id": pkt["packet_id"],
            "file": f"packets/{pkt['packet_id']}.json",
            "sha256": _sha256_bytes(_canonical_json_bytes(pkt)),
            "z3_strength_report_verified": (
                pkt["strength_report"]["provenance"] == "z3_compare_spec_strength"
            ),
        }
        for pkt in blinded_packets
    ]

    manifest = {
        "schema": SCHEMA_MANIFEST,
        "preregistration": PREREGISTRATION_DOC,
        "t7_c2_status": "not-measurable",
        "cohort_source": cohort_source,
        "rehearsal_only": is_rehearsal,
        "z3_strength_reports_verified": all_z3_verified,
        "status_note": (
            "Blinded packets prepared; T7 C2 remains not-measurable until "
            "independent human reviewers submit real verdict sheets on a "
            "non-rehearsal Z3-backed cohort."
        ),
        "cohort_size": len(blinded_packets),
        "minimum_required_cohort_size": MIN_COHORT_SIZE,
        "answer_key_sha256": answer_key_sha256,
        "packets": packet_digests,
    }
    if cohort_sha256 is not None:
        if not _SHA256_RE.fullmatch(cohort_sha256):
            raise ValueError("cohort_sha256 must be a 64-hex sha256 digest")
        manifest["cohort_file_sha256"] = cohort_sha256

    verdict_template = {
        "schema": SCHEMA_VERDICT_SHEET,
        "preregistration": PREREGISTRATION_DOC,
        "reviewer_id": "",
        "reviewer_is_independent_human": False,
        "not_packet_author_attestation": False,
        "verdicts": [
            {
                "packet_id": pkt["packet_id"],
                "verdict": "",
                "duration_seconds": None,
                "rationale": "",
                "external_reference": None,
            }
            for pkt in blinded_packets
        ],
    }

    return manifest, blinded_packets, answer_key, verdict_template


def write_blinded_bundle(
    out_dir: Path,
    *,
    answer_key_path: Path | None = None,
    cohort: tuple[CohortCase, ...] = DEFAULT_COHORT,
    salt: str = DEFAULT_REHEARSAL_SALT,
    rehearsal_only: bool | None = None,
    cohort_sha256: str | None = None,
) -> dict[str, Any]:
    """Write blinded packets, manifest, empty verdict template, and separate answer key."""
    manifest, blinded_packets, answer_key, verdict_template = build_blinded_bundle(
        cohort=cohort,
        salt=salt,
        rehearsal_only=rehearsal_only,
        cohort_sha256=cohort_sha256,
    )
    out_dir = out_dir.expanduser()
    packets_dir = out_dir / "packets"
    packets_dir.mkdir(parents=True, exist_ok=True)
    key_dest = (
        answer_key_path.expanduser()
        if answer_key_path is not None
        else out_dir / "answer_key_DO_NOT_SHARE_WITH_REVIEWERS.json"
    )
    reserved = {
        (out_dir / "packets_manifest.json").resolve(),
        (out_dir / "verdict_sheet_template.json").resolve(),
    } | {(packets_dir / f"{pkt['packet_id']}.json").resolve() for pkt in blinded_packets}
    if key_dest.resolve() in reserved:
        raise ValueError("answer_key_path must not collide with blinded packet or manifest paths")
    if key_dest.is_symlink():
        raise ValueError("answer_key_path must not be a symlink")
    out_dir_resolved = out_dir.resolve()
    if manifest["rehearsal_only"] is False and (
        answer_key_path is None
        or key_dest.resolve() == out_dir_resolved
        or key_dest.resolve().is_relative_to(out_dir_resolved)
    ):
        raise ValueError("non-rehearsal answer_key_path must be explicit and outside out_dir")
    # Packet filenames are deterministically bound to case key and salt.
    # Remove only prior generated packet files so rerunning into the same output
    # directory cannot leave stale unmanifested packets available for distribution.
    # Refuse unrelated JSON in the packet directory instead of silently letting it
    # into a `packets/*.json` distribution glob.
    unexpected_json = sorted(
        path.name for path in packets_dir.glob("*.json") if not path.name.startswith("pkt-")
    )
    if unexpected_json:
        raise ValueError(
            "packets output directory contains non-generator JSON files: " + ", ".join(unexpected_json)
        )
    for stale_packet in packets_dir.glob("pkt-*.json"):
        if stale_packet.is_symlink() or stale_packet.is_file():
            stale_packet.unlink()

    for pkt in blinded_packets:
        _write_evidence_bytes(packets_dir / f"{pkt['packet_id']}.json", _canonical_json_bytes(pkt))

    _write_evidence_bytes(out_dir / "packets_manifest.json", _canonical_json_bytes(manifest))
    _write_evidence_bytes(out_dir / "verdict_sheet_template.json", _canonical_json_bytes(verdict_template))

    key_dest.parent.mkdir(parents=True, exist_ok=True)
    _write_private_bytes(key_dest, _canonical_json_bytes(answer_key))
    return manifest


def _percentile(sorted_values: list[float], p: float) -> float:
    if not sorted_values:
        return 0.0
    if len(sorted_values) == 1:
        return sorted_values[0]
    idx = (len(sorted_values) - 1) * p
    lo = math.floor(idx)
    hi = math.ceil(idx)
    if lo == hi:
        return sorted_values[lo]
    frac = idx - lo
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac


def _cohens_kappa(labels_a: list[str], labels_b: list[str]) -> float | None:
    if len(labels_a) != len(labels_b) or not labels_a:
        return None
    n = len(labels_a)
    p_o = sum(1 for a, b in zip(labels_a, labels_b) if a == b) / n
    categories = sorted(set(labels_a) | set(labels_b))
    p_e = sum(
        (labels_a.count(cat) / n) * (labels_b.count(cat) / n)
        for cat in categories
    )
    if math.isclose(1.0 - p_e, 0.0):
        # Denominator is 0 (both raters gave a single identical category); kappa is undefined.
        return None
    return (p_o - p_e) / (1.0 - p_e)


def _is_untouched_template_row(row: dict[str, Any]) -> bool:
    return (
        row.get("verdict") == ""
        and row.get("duration_seconds") is None
        and row.get("rationale") == ""
    )


PROVENANCE_BINDING_BOUNDARY = sheet_provenance.VERDICT_BOUNDARY


def score_reviewer_verdicts(
    *,
    manifest: dict[str, Any],
    answer_key: dict[str, Any],
    verdict_sheets: list[dict[str, Any]],
    manifest_sha256: str | None = None,
    answer_key_sha256: str | None = None,
    verdict_sheet_sha256s: list[str] | None = None,
) -> dict[str, Any]:
    """Validate and score real independent human reviewer verdict sheets against the answer key."""
    problems: list[str] = []

    if manifest.get("schema") != SCHEMA_MANIFEST:
        problems.append(f"unexpected manifest schema: {manifest.get('schema')!r}")
    if answer_key.get("schema") != SCHEMA_ANSWER_KEY:
        problems.append(f"unexpected answer_key schema: {answer_key.get('schema')!r}")

    if manifest.get("rehearsal_only") is not False or answer_key.get("rehearsal_only") is not False:
        problems.append(
            "rehearsal_only builtin cohort cannot establish T7 C2; use an external private --cohort-file"
        )
    if manifest.get("z3_strength_reports_verified") is not True:
        problems.append(
            "manifest packets lack verified Z3 strength comparison reports (z3_strength_reports_verified != true)"
        )

    expected_key_sha = manifest.get("answer_key_sha256")
    canonical_key_sha = _sha256_bytes(_canonical_json_bytes(answer_key))
    artifact_key_sha = answer_key_sha256 or canonical_key_sha
    if expected_key_sha != artifact_key_sha:
        problems.append("answer_key sha256 does not match manifest answer_key_sha256")

    answer_entries = answer_key.get("entries")
    if not isinstance(answer_entries, list):
        problems.append("answer_key entries must be a list")
        answer_entries = []
    key_by_id: dict[str, dict[str, Any]] = {}
    duplicate_key_ids: set[str] = set()
    for entry in answer_entries:
        if not isinstance(entry, dict):
            problems.append("answer_key contains a non-object entry")
            continue
        pid = entry.get("packet_id")
        if isinstance(pid, str) and pid:
            if pid in key_by_id:
                duplicate_key_ids.add(pid)
            cat = entry.get("category")
            if not isinstance(cat, str) or not cat.strip():
                problems.append(f"answer_key entry {pid!r} has empty or non-string category {cat!r}")
            if entry.get("expected_verdict") not in VALID_EXPECTED_VERDICTS:
                problems.append(
                    f"answer_key entry {pid!r} has invalid expected_verdict {entry.get('expected_verdict')!r}"
                )
            key_by_id[pid] = entry
    for pid in sorted(duplicate_key_ids):
        problems.append(f"answer_key contains duplicate packet_id {pid!r}")

    manifest_packets = manifest.get("packets")
    if not isinstance(manifest_packets, list):
        problems.append("manifest packets must be a list")
        manifest_packets = []
    manifest_ids: set[str] = set()
    duplicate_manifest_ids: set[str] = set()
    for p in manifest_packets:
        if not isinstance(p, dict) or not isinstance(p.get("packet_id"), str):
            problems.append("manifest contains malformed packet entry")
            continue
        if p["packet_id"] in manifest_ids:
            duplicate_manifest_ids.add(p["packet_id"])
        manifest_ids.add(p["packet_id"])
        pkt_sha = p.get("sha256")
        if not isinstance(pkt_sha, str) or not _SHA256_RE.match(pkt_sha):
            problems.append(f"manifest packet {p['packet_id']!r} lacks a valid 64-hex sha256 digest pin")
        if p.get("z3_strength_report_verified") is not True:
            problems.append(
                f"manifest packet {p['packet_id']!r} lacks verified Z3 strength comparison report"
            )

    for pid in sorted(duplicate_manifest_ids):
        problems.append(f"manifest contains duplicate packet_id {pid!r}")
    if set(key_by_id) != manifest_ids:
        problems.append("answer_key packet IDs do not match manifest packet IDs")

    if verdict_sheet_sha256s is not None and len(verdict_sheet_sha256s) != len(verdict_sheets):
        problems.append("verdict_sheet_sha256s length does not match verdict_sheets")

    pinned_manifest_sha = manifest_sha256 or _sha256_bytes(_canonical_json_bytes(manifest))
    pinned_key_sha = answer_key_sha256 or canonical_key_sha
    if not _SHA256_RE.match(pinned_manifest_sha):
        problems.append("manifest_sha256 is not a valid 64-hex SHA-256 digest")
    if not _SHA256_RE.match(pinned_key_sha):
        problems.append("answer_key_sha256 is not a valid 64-hex SHA-256 digest")
    cohort_file_sha = manifest.get("cohort_file_sha256")
    if cohort_file_sha is not None and (
        not isinstance(cohort_file_sha, str) or not _SHA256_RE.fullmatch(cohort_file_sha)
    ):
        problems.append("manifest cohort_file_sha256 is not a valid 64-hex SHA-256 digest")

    valid_sheets: list[dict[str, Any]] = []
    pinned_sheet_digests: list[dict[str, str]] = []
    seen_reviewers: set[str] = set()
    for idx, sheet in enumerate(verdict_sheets):
        if not isinstance(sheet, dict) or sheet.get("schema") != SCHEMA_VERDICT_SHEET:
            problems.append(f"verdict sheet #{idx} has invalid schema")
            continue
        reviewer_id = sheet.get("reviewer_id")
        if not isinstance(reviewer_id, str) or _is_forbidden_reviewer_id(reviewer_id):
            problems.append(
                f"verdict sheet #{idx} has missing or forbidden synthetic reviewer_id: {reviewer_id!r}"
            )
            continue
        norm_reviewer = reviewer_id.strip()
        if norm_reviewer in seen_reviewers:
            problems.append(f"duplicate reviewer_id {norm_reviewer!r}")
            continue
        if sheet.get("reviewer_is_independent_human") is not True:
            problems.append(f"reviewer {norm_reviewer!r} did not attest reviewer_is_independent_human=true")
            continue
        if sheet.get("not_packet_author_attestation") is not True:
            problems.append(f"reviewer {norm_reviewer!r} did not attest not_packet_author_attestation=true")
            continue

        verdicts = sheet.get("verdicts")
        if not isinstance(verdicts, list) or not verdicts:
            problems.append(f"reviewer {norm_reviewer!r} submitted no verdicts")
            continue

        cleaned_verdicts: dict[str, dict[str, Any]] = {}
        sheet_ok = True
        for row in verdicts:
            if not isinstance(row, dict):
                problems.append(f"reviewer {norm_reviewer!r} has non-object verdict row")
                sheet_ok = False
                continue
            if _is_untouched_template_row(row):
                # Allow split-cohort reviews where unassigned template rows remain completely blank.
                continue
            pid = row.get("packet_id")
            verdict = row.get("verdict")
            duration = row.get("duration_seconds")
            rationale = row.get("rationale")
            if pid not in key_by_id:
                problems.append(f"reviewer {norm_reviewer!r} referenced unknown packet_id {pid!r}")
                sheet_ok = False
                continue
            if pid in cleaned_verdicts:
                problems.append(f"reviewer {norm_reviewer!r} submitted duplicate verdict for {pid!r}")
                sheet_ok = False
                continue
            if verdict not in VALID_VERDICTS:
                problems.append(f"reviewer {norm_reviewer!r} submitted invalid verdict {verdict!r} for {pid!r}")
                sheet_ok = False
                continue
            if (
                isinstance(duration, bool)
                or not isinstance(duration, (int, float))
                or not math.isfinite(duration)
                or duration < 0
            ):
                problems.append(f"reviewer {norm_reviewer!r} submitted invalid duration_seconds for {pid!r}")
                sheet_ok = False
                continue
            if not isinstance(rationale, str) or not rationale.strip():
                problems.append(f"reviewer {norm_reviewer!r} omitted rationale for {pid!r}")
                sheet_ok = False
                continue
            cleaned_verdicts[pid] = {
                "packet_id": pid,
                "verdict": verdict,
                "duration_seconds": float(duration),
                "rationale": rationale.strip(),
            }

        if sheet_ok and not cleaned_verdicts:
            problems.append(f"reviewer {norm_reviewer!r} submitted no filled verdicts")
            sheet_ok = False

        if sheet_ok:
            sheet_sha = (
                verdict_sheet_sha256s[idx]
                if verdict_sheet_sha256s is not None and idx < len(verdict_sheet_sha256s)
                else _sha256_bytes(_canonical_json_bytes(sheet))
            )
            if not _SHA256_RE.match(sheet_sha):
                problems.append(f"reviewer {norm_reviewer!r} verdict sheet sha256 is invalid")
                continue
            seen_reviewers.add(norm_reviewer)
            valid_sheets.append({"reviewer_id": norm_reviewer, "verdicts": cleaned_verdicts})
            pinned_sheet_digests.append({"reviewer_id": norm_reviewer, "sha256": sheet_sha})

    total_judgments = 0
    agreed_judgments = 0
    needs_more_context_count = 0
    durations: list[float] = []
    per_category: dict[str, dict[str, int]] = {
        cat: {"total": 0, "agreed": 0, "needs_more_context": 0}
        for cat in REQUIRED_CATEGORIES
    }
    scored_packet_ids: set[str] = set()
    scored_categories: set[str] = set()

    for sheet in valid_sheets:
        for pid, row in sheet["verdicts"].items():
            key_entry = key_by_id[pid]
            cat = key_entry["category"]
            expected = key_entry["expected_verdict"]
            bucket = per_category.setdefault(cat, {"total": 0, "agreed": 0, "needs_more_context": 0})
            total_judgments += 1
            bucket["total"] += 1
            scored_packet_ids.add(pid)
            scored_categories.add(cat)
            durations.append(row["duration_seconds"])
            if row["verdict"] == "needs_more_context":
                needs_more_context_count += 1
                bucket["needs_more_context"] += 1
            elif row["verdict"] == expected:
                agreed_judgments += 1
                bucket["agreed"] += 1

    pairwise_agreement: list[dict[str, Any]] = []
    for i in range(len(valid_sheets)):
        for j in range(i + 1, len(valid_sheets)):
            a = valid_sheets[i]
            b = valid_sheets[j]
            shared = sorted(set(a["verdicts"]) & set(b["verdicts"]))
            if not shared:
                continue
            labels_a = [a["verdicts"][pid]["verdict"] for pid in shared]
            labels_b = [b["verdicts"][pid]["verdict"] for pid in shared]
            raw = sum(1 for x, y in zip(labels_a, labels_b) if x == y) / len(shared)
            kappa = _cohens_kappa(labels_a, labels_b)
            pairwise_agreement.append(
                {
                    "reviewer_a": a["reviewer_id"],
                    "reviewer_b": b["reviewer_id"],
                    "shared_packets": len(shared),
                    "raw_agreement": round(raw, 4),
                    "cohens_kappa": round(kappa, 4) if kappa is not None else None,
                }
            )

    missing_categories = sorted(set(REQUIRED_CATEGORIES) - scored_categories)
    unscored_packet_ids = sorted(manifest_ids - scored_packet_ids)
    if unscored_packet_ids:
        problems.append(
            "unscored manifest packets remain: " + ", ".join(unscored_packet_ids)
        )
    if len(scored_packet_ids) < MIN_COHORT_SIZE:
        problems.append(
            f"only {len(scored_packet_ids)} distinct packets scored (minimum {MIN_COHORT_SIZE} required for T7 C2)"
        )
    if missing_categories:
        problems.append(f"missing required categories: {', '.join(missing_categories)}")
    if not valid_sheets:
        problems.append("no valid independent human reviewer verdict sheets supplied")

    t7_c2_status = "measured" if not problems else "not-measurable"
    sorted_durations = sorted(durations)
    digest_pins: dict[str, Any] = {
        "manifest_sha256": pinned_manifest_sha,
        "answer_key_sha256": pinned_key_sha,
        "verdict_sheets": pinned_sheet_digests,
    }
    if isinstance(cohort_file_sha, str):
        digest_pins["cohort_file_sha256"] = cohort_file_sha

    return {
        "schema": SCHEMA_SCORE_REPORT,
        "preregistration": PREREGISTRATION_DOC,
        "t7_c2_status": t7_c2_status,
        "provenance_binding": {
            "mode": "unbound",
            "verdict_artifact_sha256s": [],
            "boundary": PROVENANCE_BINDING_BOUNDARY,
        },
        "problems": problems,
        "digest_pins": digest_pins,
        "reviewer_count": len(valid_sheets),
        "scored_packet_count": len(scored_packet_ids),
        "total_judgments": total_judgments,
        "overall_agreement_rate": round(agreed_judgments / total_judgments, 4) if total_judgments else None,
        "needs_more_context_rate": (
            round(needs_more_context_count / total_judgments, 4) if total_judgments else None
        ),
        "duration_seconds": {
            "median": round(statistics.median(sorted_durations), 2) if sorted_durations else None,
            "p90": round(_percentile(sorted_durations, 0.90), 2) if sorted_durations else None,
        },
        "per_category": {
            cat: {
                **counts,
                "agreement_rate": (
                    round(counts["agreed"] / counts["total"], 4) if counts["total"] else None
                ),
            }
            for cat, counts in sorted(per_category.items())
        },
        "inter_rater_agreement": pairwise_agreement,
    }


def _private_salt_error(salt: str | None) -> str | None:
    if salt is None or not salt.strip():
        return "--salt is required for non-rehearsal external cohorts"
    if salt == DEFAULT_REHEARSAL_SALT:
        return "--salt must be a private random value, not the documented rehearsal default"
    if not PRIVATE_SALT_RE.fullmatch(salt):
        return "--salt must be at least 32 lowercase hex characters of private randomness"
    return None


def _add_agent_z3_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--mumei-agent-repo",
        default=None,
        help="Sibling mumei-agent checkout (default: ../mumei-agent relative to mumei-demo)",
    )
    parser.add_argument(
        "--mumei-agent-python",
        default=None,
        help="mumei-agent virtualenv Python (default: MUMEI_AGENT_PYTHON or <repo>/.venv/bin/python)",
    )
    parser.add_argument(
        "--z3-timeout-ms",
        type=int,
        default=2000,
        help="Per-case Z3 timeout passed to mumei-agent compare_atom_specs (default: 2000)",
    )


def _cohort_build_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], Path, Path]:
    seed = load_cohort_seed(Path(args.seed_file).expanduser())
    agent_repo = (
        Path(args.mumei_agent_repo).expanduser()
        if args.mumei_agent_repo
        else _default_mumei_agent_repo()
    )
    if not (agent_repo / "agent" / "spec_strength.py").is_file():
        raise ValueError(f"mumei-agent checkout not found or incomplete: {agent_repo}")
    agent_python = _resolve_mumei_agent_python(agent_repo, args.mumei_agent_python)
    return seed, agent_repo.resolve(), agent_python


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="t7c2_blinded_packets.py",
        description=(
            "Build Z3-backed T7 C2 cohorts, generate blinded human-review packets, "
            "and score independent human verdicts."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    build = sub.add_parser(
        "build-cohort",
        help="Build a private external cohort by running real mumei-agent Z3 comparisons on a seed file",
    )
    build.add_argument("--seed-file", required=True, help="Private cohort seed JSON (schema mumei-demo.t7c2-cohort-seed/v0)")
    build.add_argument("--output", required=True, help="Private built cohort JSON output (contains ground truth)")
    _add_agent_z3_args(build)

    gen_seed = sub.add_parser(
        "generate-from-seed",
        help="Build a Z3-backed external cohort and generate blinded packets in one deterministic workflow",
    )
    gen_seed.add_argument("--seed-file", required=True, help="Private cohort seed JSON (schema mumei-demo.t7c2-cohort-seed/v0)")
    gen_seed.add_argument("--out-dir", required=True, help="Output directory for blinded packets and manifest")
    gen_seed.add_argument(
        "--answer-key-out",
        required=True,
        help="Separate private path for the answer key (keep away from reviewers)",
    )
    gen_seed.add_argument(
        "--cohort-out",
        required=True,
        help="Separate private path for the built cohort JSON (contains ground truth)",
    )
    gen_seed.add_argument("--salt", default=None, help="Private random deterministic blinding salt (required for production cohorts)")
    _add_agent_z3_args(gen_seed)

    gen = sub.add_parser("generate", help="Generate blinded packets, manifest, empty verdict template, and separate answer key")
    gen.add_argument("--out-dir", required=True, help="Output directory for blinded packets and manifest")
    gen.add_argument(
        "--answer-key-out",
        default=None,
        help="Separate private answer-key path outside --out-dir (required with --cohort-file)",
    )
    gen.add_argument(
        "--cohort-file",
        default=None,
        help="External private cohort JSON file (required for real non-rehearsal T7 C2 studies)",
    )
    gen.add_argument("--salt", default=None, help="Private random deterministic blinding salt (required with --cohort-file)")

    score = sub.add_parser("score", help="Score independent human reviewer verdict sheets against the answer key")
    score.add_argument("--manifest", required=True, help="Path to packets_manifest.json")
    score.add_argument("--answer-key", required=True, help="Path to answer key JSON")
    score.add_argument("--verdicts", required=True, nargs="+", help="One or more human reviewer verdict sheet JSON files")
    score.add_argument("--output", default=None, help="Optional output path for score report JSON")
    score.add_argument(
        "--sheet-provenance",
        action="append",
        default=[],
        metavar="SHEET=DIR",
        help="Opt-in strict provenance binding: bind each verdict sheet path (exactly as passed to --verdicts) "
        "to its sealed I1 session directory; repeat once per sheet. When present, every sheet must bind "
        "or the scorer exits nonzero without writing any report",
    )
    execution.add_arguments(score)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "build-cohort":
        try:
            seed, agent_repo, agent_python = _cohort_build_inputs(args)
            built = build_cohort_from_seed(
                seed,
                agent_python=agent_python,
                agent_repo=agent_repo,
                z3_timeout_ms=args.z3_timeout_ms,
            )
        except (OSError, json.JSONDecodeError, ValueError, subprocess.SubprocessError) as exc:
            print(f"Error: cannot build cohort: {exc}", file=sys.stderr)
            return 1

        out_path = Path(args.output).expanduser()
        if out_path.resolve() == Path(args.seed_file).expanduser().resolve():
            print("Error: --output must not overwrite --seed-file", file=sys.stderr)
            return 1
        out_path.parent.mkdir(parents=True, exist_ok=True)
        _write_private_bytes(out_path, _canonical_json_bytes(built))
        print(
            f"Built {len(built['cases'])}-case Z3-backed T7 C2 cohort in {args.output} "
            f"(schema={built['schema']}, z3_version={built['generator']['z3_version']})"
        )
        return 0

    if args.command == "generate-from-seed":
        out_dir = Path(args.out_dir).expanduser().resolve()
        seed_path = Path(args.seed_file).expanduser().resolve()
        answer_key_path = Path(args.answer_key_out).expanduser().resolve()
        cohort_out = Path(args.cohort_out).expanduser().resolve()
        if len({seed_path, answer_key_path, cohort_out}) != 3:
            print("Error: seed, answer-key and built-cohort paths must be distinct", file=sys.stderr)
            return 1
        for label, private_path in (
            ("--seed-file", seed_path),
            ("--answer-key-out", answer_key_path),
            ("--cohort-out", cohort_out),
        ):
            if private_path == out_dir or private_path.is_relative_to(out_dir):
                print(f"Error: {label} must be outside --out-dir because it contains ground truth", file=sys.stderr)
                return 1

        salt_error = _private_salt_error(args.salt)
        if salt_error:
            print(f"Error: {salt_error}", file=sys.stderr)
            return 1

        try:
            seed, agent_repo, agent_python = _cohort_build_inputs(args)
            built = build_cohort_from_seed(
                seed,
                agent_python=agent_python,
                agent_repo=agent_repo,
                z3_timeout_ms=args.z3_timeout_ms,
            )
            cohort = parse_external_cohort(built)
        except (OSError, json.JSONDecodeError, ValueError, subprocess.SubprocessError) as exc:
            print(f"Error: cannot build cohort from seed: {exc}", file=sys.stderr)
            return 1

        cohort_bytes = _canonical_json_bytes(built)
        cohort_out.parent.mkdir(parents=True, exist_ok=True)
        _write_private_bytes(cohort_out, cohort_bytes)
        try:
            manifest = write_blinded_bundle(
                out_dir,
                answer_key_path=answer_key_path,
                cohort=cohort,
                salt=args.salt,
                rehearsal_only=False,
                cohort_sha256=_sha256_bytes(cohort_bytes),
            )
        except (OSError, ValueError) as exc:
            print(f"Error: cannot write blinded bundle: {exc}", file=sys.stderr)
            return 1
        print(
            f"Generated {manifest['cohort_size']} blinded T7 C2 packets in {args.out_dir} "
            f"(t7_c2_status={manifest['t7_c2_status']}, rehearsal_only=False, "
            f"cohort_sha256={manifest['cohort_file_sha256']})"
        )
        return 0

    if args.command == "generate":
        cohort_sha256 = None
        answer_key_path = Path(args.answer_key_out).expanduser() if args.answer_key_out else None
        if args.cohort_file:
            salt_error = _private_salt_error(args.salt)
            if salt_error:
                print(f"Error: {salt_error}", file=sys.stderr)
                return 1
            try:
                cohort_path = Path(args.cohort_file).expanduser()
                cohort_bytes = cohort_path.read_bytes()
                cohort = parse_external_cohort(_loads_json_strict(cohort_bytes.decode("utf-8")))
                cohort_sha256 = _sha256_bytes(cohort_bytes)
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, KeyError, ValueError) as exc:
                print(f"Error: cannot load external cohort file: {exc}", file=sys.stderr)
                return 1
            invalid_z3 = [case.case_key for case in cohort if not _is_valid_z3_strength_report(case.z3_strength_report)]
            if invalid_z3:
                print(
                    "Error: external cohort has missing/malformed Z3 strength reports for: "
                    + ", ".join(invalid_z3),
                    file=sys.stderr,
                )
                return 1
            rehearsal_only = False
            out_dir_resolved = Path(args.out_dir).expanduser().resolve()
            if cohort_path.resolve() == out_dir_resolved or cohort_path.resolve().is_relative_to(out_dir_resolved):
                print("Error: --cohort-file must be outside --out-dir because it contains ground truth", file=sys.stderr)
                return 1
            if answer_key_path is None:
                print("Error: --answer-key-out is required for non-rehearsal external cohorts", file=sys.stderr)
                return 1
            if answer_key_path.resolve() == out_dir_resolved or answer_key_path.resolve().is_relative_to(out_dir_resolved):
                print("Error: --answer-key-out must be outside --out-dir because it contains ground truth", file=sys.stderr)
                return 1
            if answer_key_path.resolve() == cohort_path.resolve():
                print("Error: --answer-key-out must be distinct from --cohort-file", file=sys.stderr)
                return 1
        else:
            cohort = DEFAULT_COHORT
            rehearsal_only = True

        try:
            manifest = write_blinded_bundle(
                Path(args.out_dir),
                answer_key_path=answer_key_path,
                cohort=cohort,
                salt=args.salt or DEFAULT_REHEARSAL_SALT,
                rehearsal_only=rehearsal_only,
                cohort_sha256=cohort_sha256,
            )
        except (OSError, ValueError) as exc:
            print(f"Error: cannot write blinded bundle: {exc}", file=sys.stderr)
            return 1
        print(
            f"Generated {manifest['cohort_size']} blinded T7 C2 packets in {args.out_dir} "
            f"(t7_c2_status={manifest['t7_c2_status']}, rehearsal_only={manifest['rehearsal_only']})"
        )
        return 0

    if args.command == "score":
        try:
            bound = execution.prepare(args, "t7c2", [Path(path).expanduser() for path in args.verdicts])
        except execution.ExecutionBindingError as exc:
            return execution.refuse(str(exc))
        try:
            manifest_bytes = Path(args.manifest).expanduser().read_bytes()
            answer_key_bytes = Path(args.answer_key).expanduser().read_bytes()
            verdict_bytes_list = (
                [sheet.raw for sheet in bound.sheets] if bound is not None
                else [Path(p).expanduser().read_bytes() for p in args.verdicts]
            )
            manifest = _loads_json_strict(manifest_bytes.decode("utf-8"))
            answer_key = _loads_json_strict(answer_key_bytes.decode("utf-8"))
            sheets = [_loads_json_strict(b.decode("utf-8")) for b in verdict_bytes_list]
        except (OSError, ValueError, RecursionError) as exc:
            if bound is not None:
                return execution.refuse(f"cannot read scoring input JSON: {exc}")
            if isinstance(exc, RecursionError):
                raise
            print(f"Error: cannot read input JSON: {exc}", file=sys.stderr)
            return 1

        strict_pairs: dict[str, str] = {}
        if args.sheet_provenance:
            for item in args.sheet_provenance:
                sheet_key, sep, session_dir = item.partition("=")
                if not sep or not sheet_key or not session_dir:
                    print(f"Error: malformed --sheet-provenance pair (expected SHEET=DIR): {item!r}", file=sys.stderr)
                    return 1
                if sheet_key in strict_pairs:
                    print(f"Error: duplicate --sheet-provenance sheet path: {sheet_key!r}", file=sys.stderr)
                    return 1
                strict_pairs[sheet_key] = session_dir
            sheet_paths = list(args.verdicts)
            if len(set(sheet_paths)) != len(sheet_paths) or set(strict_pairs) != set(sheet_paths):
                print(
                    "Error: strict provenance binding requires exactly one --sheet-provenance pair per --verdicts sheet",
                    file=sys.stderr,
                )
                return 1

        verdict_artifact_sha256s = [s.proof()["verdict_sha256"] for s in bound.sheets] if bound is not None else []
        if strict_pairs:
            for sheet_path, sheet_bytes in zip(args.verdicts, verdict_bytes_list):
                verdict = sheet_provenance.verify_sheet_provenance(
                    sheet_bytes=sheet_bytes,
                    session_dir=Path(strict_pairs[sheet_path]).expanduser(),
                )
                if verdict["verdict"] != "bound":
                    print(
                        f"Error: strict provenance binding unbound for {sheet_path!r}: {verdict['failure_reason']}",
                        file=sys.stderr,
                    )
                    return 1
                verdict_artifact_sha256s.append(_sha256_bytes(sheet_provenance.verdict_canonical_bytes(verdict)))

        try:
            report = score_reviewer_verdicts(
                manifest=manifest,
                answer_key=answer_key,
                verdict_sheets=sheets,
                manifest_sha256=_sha256_bytes(manifest_bytes),
                answer_key_sha256=_sha256_bytes(answer_key_bytes),
                verdict_sheet_sha256s=[_sha256_bytes(b) for b in verdict_bytes_list],
            )
        except (AttributeError, TypeError, ValueError, OverflowError, RecursionError):
            if bound is not None:
                return execution.refuse("invalid scoring input")
            raise
        if strict_pairs or bound is not None:
            report["provenance_binding"] = {
                "mode": "strict",
                "verdict_artifact_sha256s": verdict_artifact_sha256s,
                "boundary": PROVENANCE_BINDING_BOUNDARY,
            }
        if bound is not None:
            if report["t7_c2_status"] != "measured":
                return execution.refuse("; ".join(report["problems"][:30]))
            report["execution_binding"] = bound.binding()
        rendered = _canonical_json_bytes(report).decode("utf-8")
        if args.output:
            out_path = Path(args.output).expanduser()
            input_paths = {
                Path(args.manifest).expanduser().resolve(),
                Path(args.answer_key).expanduser().resolve(),
                *(Path(p).expanduser().resolve() for p in args.verdicts),
            }
            if out_path.resolve() in input_paths:
                if bound is not None:
                    return execution.refuse("--output must not alias a scoring input")
                print("Error: --output must not overwrite an input JSON file", file=sys.stderr)
                return 1
            if bound is not None:
                return bound.finish(rendered.encode("utf-8"))
            out_path.parent.mkdir(parents=True, exist_ok=True)
            if strict_pairs:
                # Strict provenance-binding mode is write-once evidence: a differing
                # pre-existing report is never overwritten; only a byte-identical
                # collision is tolerated. No write-then-delete.
                try:
                    evidence_containment.write_bytes_once_or_identical(out_path, rendered.encode("utf-8"))
                except (
                    evidence_containment.OverwriteConflict,
                    evidence_containment.SymlinkTargetRefused,
                    OSError,
                ) as exc:
                    print(f"Error: cannot write score report: {exc}", file=sys.stderr)
                    return 1
            else:
                evidence_containment.atomic_replace_bytes(out_path, rendered.encode("utf-8"))
        else:
            print(rendered, end="")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
