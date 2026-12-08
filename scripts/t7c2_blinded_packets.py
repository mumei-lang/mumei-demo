"""T7 C2 blinded human-review packet generator and independent verdict scorer.

Implements Track B of
docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md
(v0.7.5 roadmap: mumei#1713, resolving T7 C2 `not-measurable` in mumei#1712).

Hard boundaries:
- Generates blinded review packets and an empty reviewer verdict template;
  NEVER fabricates or simulates human verdicts.
- Blinded packets strip ground-truth labels, negative-control flags, and
  `auto_provisional` eligibility so reviewers decide strictly on source,
  contract diff, failure classification, and strength comparison.
- Scorer rejects synthetic/automated reviewer identities and refuses to emit
  `t7_c2_status == "measured"` until at least 10 blinded packets spanning all
  3 pre-registered categories have real independent human verdicts.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

SCHEMA_PACKET = "mumei-demo.t7c2-blinded-packet/v0"
SCHEMA_MANIFEST = "mumei-demo.t7c2-packets-manifest/v0"
SCHEMA_ANSWER_KEY = "mumei-demo.t7c2-answer-key/v0"
SCHEMA_VERDICT_SHEET = "mumei-demo.t7c2-reviewer-verdicts/v0"
SCHEMA_SCORE_REPORT = "mumei-demo.t7c2-score-report/v0"

PREREGISTRATION_DOC = "docs/analysis/2026-12-08-oss-audit-and-human-review-t7c2-preregistration.md"

VALID_VERDICTS = (
    "approve_spec_change",
    "reject_spec_change",
    "fix_implementation",
    "needs_more_context",
)

REQUIRED_CATEGORIES = (
    "missing_assumption",
    "weakening",
    "implementation_bug",
)

MIN_COHORT_SIZE = 10

# Forbidden synthetic/automated reviewer prefixes/names — T7 C2 requires real humans.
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
        failure_classification="missing_assumption",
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
        failure_classification="missing_assumption",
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
        failure_classification="spec_error",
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
        failure_classification="spec_error",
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
        failure_classification="vacuity",
        counterexample_summary="Z3 vacuity check: after_requires (amount > 0 && amount < 0) is unsatisfiable.",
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
        failure_classification="spec_error",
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
        failure_classification="implementation_bug",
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
        failure_classification="implementation_bug",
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
        failure_classification="implementation_bug",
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
        failure_classification="implementation_bug",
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


def _blinded_packet_id(case_key: str, salt: str) -> str:
    digest = hashlib.sha256(f"{salt}:{case_key}".encode("utf-8")).hexdigest()
    return f"pkt-{digest[:12]}"


def _is_forbidden_reviewer_id(reviewer_id: str) -> bool:
    normalized = reviewer_id.strip().lower()
    if not normalized:
        return True
    if normalized in _FORBIDDEN_REVIEWER_TOKENS:
        return True
    tokens = [tok for tok in re.split(r"[^a-z0-9]+", normalized) if tok]
    return any(tok in _FORBIDDEN_REVIEWER_TOKENS for tok in tokens)


def build_blinded_bundle(
    *,
    cohort: tuple[CohortCase, ...] = DEFAULT_COHORT,
    salt: str = "t7c2-v0.7.5-cohort1",
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, Any], dict[str, Any]]:
    """Build deterministic blinded packets, manifest, separate answer key, and empty verdict template.

    Returns `(manifest, blinded_packets, answer_key, verdict_template)`.
    Packets are ordered strictly by blinded `packet_id` so presentation order
    never leaks category or negative-control grouping.
    """
    seen_ids: set[str] = set()
    paired: list[tuple[str, dict[str, Any], dict[str, Any]]] = []

    for case in cohort:
        packet_id = _blinded_packet_id(case.case_key, salt)
        if packet_id in seen_ids:
            raise ValueError(f"blinded packet ID collision for {case.case_key!r}")
        seen_ids.add(packet_id)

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
            "strength_report": {
                "strength_relation": case.strength_relation,
                "summary": case.strength_summary,
            },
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
        "salt": salt,
        "entries": answer_key_entries,
    }
    answer_key_sha256 = _sha256_bytes(_canonical_json_bytes(answer_key))

    packet_digests = [
        {
            "packet_id": pkt["packet_id"],
            "file": f"packets/{pkt['packet_id']}.json",
            "sha256": _sha256_bytes(_canonical_json_bytes(pkt)),
        }
        for pkt in blinded_packets
    ]

    manifest = {
        "schema": SCHEMA_MANIFEST,
        "preregistration": PREREGISTRATION_DOC,
        "t7_c2_status": "not-measurable",
        "status_note": (
            "Blinded packets prepared; T7 C2 remains not-measurable until "
            "independent human reviewers submit real verdict sheets."
        ),
        "cohort_size": len(blinded_packets),
        "minimum_required_cohort_size": MIN_COHORT_SIZE,
        "answer_key_sha256": answer_key_sha256,
        "packets": packet_digests,
    }

    verdict_template = {
        "schema": SCHEMA_VERDICT_SHEET,
        "preregistration": PREREGISTRATION_DOC,
        "reviewer_id": "",
        "reviewer_is_independent_human": True,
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
    salt: str = "t7c2-v0.7.5-cohort1",
) -> dict[str, Any]:
    """Write blinded packets, manifest, empty verdict template, and separate answer key."""
    manifest, blinded_packets, answer_key, verdict_template = build_blinded_bundle(
        cohort=cohort,
        salt=salt,
    )
    out_dir = out_dir.expanduser()
    packets_dir = out_dir / "packets"
    packets_dir.mkdir(parents=True, exist_ok=True)

    for pkt in blinded_packets:
        (packets_dir / f"{pkt['packet_id']}.json").write_bytes(_canonical_json_bytes(pkt))

    (out_dir / "packets_manifest.json").write_bytes(_canonical_json_bytes(manifest))
    (out_dir / "verdict_sheet_template.json").write_bytes(_canonical_json_bytes(verdict_template))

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
    key_dest.parent.mkdir(parents=True, exist_ok=True)
    key_dest.write_bytes(_canonical_json_bytes(answer_key))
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
        return 1.0 if math.isclose(p_o, 1.0) else 0.0
    return (p_o - p_e) / (1.0 - p_e)


def score_reviewer_verdicts(
    *,
    manifest: dict[str, Any],
    answer_key: dict[str, Any],
    verdict_sheets: list[dict[str, Any]],
) -> dict[str, Any]:
    """Validate and score real independent human reviewer verdict sheets against the answer key."""
    problems: list[str] = []

    if manifest.get("schema") != SCHEMA_MANIFEST:
        problems.append(f"unexpected manifest schema: {manifest.get('schema')!r}")
    if answer_key.get("schema") != SCHEMA_ANSWER_KEY:
        problems.append(f"unexpected answer_key schema: {answer_key.get('schema')!r}")

    expected_key_sha = manifest.get("answer_key_sha256")
    actual_key_sha = _sha256_bytes(_canonical_json_bytes(answer_key))
    if expected_key_sha != actual_key_sha:
        problems.append("answer_key sha256 does not match manifest answer_key_sha256")

    key_by_id: dict[str, dict[str, Any]] = {}
    for entry in answer_key.get("entries", []):
        pid = entry.get("packet_id")
        if isinstance(pid, str) and pid:
            key_by_id[pid] = entry

    manifest_ids = {
        p["packet_id"]
        for p in manifest.get("packets", [])
        if isinstance(p, dict) and isinstance(p.get("packet_id"), str)
    }
    if set(key_by_id) != manifest_ids:
        problems.append("answer_key packet IDs do not match manifest packet IDs")

    valid_sheets: list[dict[str, Any]] = []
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

        if sheet_ok:
            seen_reviewers.add(norm_reviewer)
            valid_sheets.append({"reviewer_id": norm_reviewer, "verdicts": cleaned_verdicts})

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

    return {
        "schema": SCHEMA_SCORE_REPORT,
        "preregistration": PREREGISTRATION_DOC,
        "t7_c2_status": t7_c2_status,
        "problems": problems,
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="t7c2_blinded_packets.py",
        description="Generate blinded T7 C2 human-review packets and score independent human verdicts.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="Generate blinded packets, manifest, empty verdict template, and separate answer key")
    gen.add_argument("--out-dir", required=True, help="Output directory for blinded packets and manifest")
    gen.add_argument(
        "--answer-key-out",
        default=None,
        help="Optional separate path for the answer key (keep away from reviewers)",
    )
    gen.add_argument("--salt", default="t7c2-v0.7.5-cohort1", help="Deterministic blinding salt")

    score = sub.add_parser("score", help="Score independent human reviewer verdict sheets against the answer key")
    score.add_argument("--manifest", required=True, help="Path to packets_manifest.json")
    score.add_argument("--answer-key", required=True, help="Path to answer key JSON")
    score.add_argument("--verdicts", required=True, nargs="+", help="One or more human reviewer verdict sheet JSON files")
    score.add_argument("--output", default=None, help="Optional output path for score report JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "generate":
        manifest = write_blinded_bundle(
            Path(args.out_dir),
            answer_key_path=Path(args.answer_key_out) if args.answer_key_out else None,
            salt=args.salt,
        )
        print(
            f"Generated {manifest['cohort_size']} blinded T7 C2 packets in {args.out_dir} "
            f"(t7_c2_status={manifest['t7_c2_status']})"
        )
        return 0

    if args.command == "score":
        try:
            manifest = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
            answer_key = json.loads(Path(args.answer_key).read_text(encoding="utf-8"))
            sheets = [json.loads(Path(p).read_text(encoding="utf-8")) for p in args.verdicts]
        except (OSError, json.JSONDecodeError) as exc:
            print(f"Error: cannot read input JSON: {exc}", file=sys.stderr)
            return 1

        report = score_reviewer_verdicts(
            manifest=manifest,
            answer_key=answer_key,
            verdict_sheets=sheets,
        )
        rendered = _canonical_json_bytes(report).decode("utf-8")
        if args.output:
            out_path = Path(args.output).expanduser()
            input_paths = {
                Path(args.manifest).expanduser().resolve(),
                Path(args.answer_key).expanduser().resolve(),
                *(Path(p).expanduser().resolve() for p in args.verdicts),
            }
            if out_path.resolve() in input_paths:
                print("Error: --output must not overwrite an input JSON file", file=sys.stderr)
                return 1
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(rendered, encoding="utf-8")
        else:
            print(rendered, end="")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
