"""Build the digest-pinned Starlette positive-control execution report."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import evidence_containment as ec
import positive_control_adjudication_common as adj_common

ARTIFACT_ROOT = Path("proofs/oss_positive_control_starlette_form_limit")
REPORT_PATH = Path("docs/analysis/2026-12-11-starlette-positive-control-execution.md")
PREREGISTRATION_MERGE_COMMIT = "d3ad01510538d1042823528b1f9943d5eccd577d"
TARGET_MANIFEST_SHA256 = "346c4d5e6ed5da701a49ef198eb0ff11d9ea49298538cc620782b13ea200664f"
RUN_IDS = ["starlette_form_vulnerable", "starlette_form_patched"]
CANONICAL_PRE_ADJUDICATION_BUCKETS = [
    "positive_control_candidate_unconfirmed",
    "unadjudicated_machine_finding",
    "unsupported_or_inconclusive",
    "environment_or_budget_failure",
]


def sha256_path(path: Path) -> str:
    return hashlib.sha256(adj_common.read_pinned_input_bytes(path)).hexdigest()


def load_json(path: Path) -> dict:
    """Strict JSON load of a pinned evidence artifact through the zero-read
    containment closure: symlink components and non-regular targets are
    rejected before the file is ever opened, and duplicate keys/non-finite
    literals are controlled parse failures — never silent acceptance."""
    return adj_common.strict_loads(adj_common.read_pinned_input_bytes(path))


def count_key(findings: list[dict], key: str) -> Counter:
    return Counter(str(finding.get(key)) for finding in findings)


def counter_text(counter: Counter) -> str:
    if not counter:
        return "{}"
    return "{" + ", ".join(f"{key}: {counter[key]}" for key in sorted(counter)) + "}"


CONCLUSIVE_VERIFICATION_STATUSES = {"verified", "refuted"}


def function_statuses(mapping: object) -> list[str]:
    if not isinstance(mapping, dict):
        return []
    statuses = []
    for value in mapping.values():
        if isinstance(value, str):
            statuses.append(value)
        elif isinstance(value, dict):
            statuses.extend(item for item in value.values() if isinstance(item, str))
    return statuses


def non_empty_conclusive_function_projection(value: object) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    return all(isinstance(status, str) and status in CONCLUSIVE_VERIFICATION_STATUSES for status in value.values())


def non_empty_conclusive_directory_projection(value: object) -> bool:
    if not isinstance(value, dict) or not value:
        return False
    return all(non_empty_conclusive_function_projection(mapping) for mapping in value.values())


def verification_conclusive_for_miss(audit: dict) -> bool:
    directory_status = audit.get("verification_status")
    if directory_status not in CONCLUSIVE_VERIFICATION_STATUSES:
        return False
    directory_mapping = audit.get("function_verification")
    if directory_status == "refuted" and not non_empty_conclusive_directory_projection(directory_mapping):
        return False
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        return False
    for row in file_results:
        if not isinstance(row, dict) or row.get("verification_status") not in CONCLUSIVE_VERIFICATION_STATUSES:
            return False
        if row.get("verification_status") == "refuted" and not non_empty_conclusive_function_projection(row.get("function_verification")):
            return False
        if any(status not in CONCLUSIVE_VERIFICATION_STATUSES for status in function_statuses(row.get("function_verification"))):
            return False
    return all(status in CONCLUSIVE_VERIFICATION_STATUSES for status in function_statuses(directory_mapping))


def extraction_surface_complete(audit: dict) -> bool:
    extraction = audit.get("extraction_summary") if isinstance(audit.get("extraction_summary"), dict) else {}
    return (
        extraction.get("status") == "full_success"
        and not audit.get("errors")
        and not audit.get("skipped_rate_limited_files")
    )


def operational_surface_complete(audit: dict, run_row: dict) -> bool:
    return (
        run_row.get("exit_code") == 0
        and extraction_surface_complete(audit)
        and verification_conclusive_for_miss(audit)
    )


def enumerate_pinned_artifacts(root: Path) -> list[Path]:
    """Enumerate digest-pin artifacts under the evidence root with a containment
    closure over the enumeration itself.

    ``Path.rglob`` silently does not recurse into symlinked directories, so a
    symlinked parent (e.g. ``inputs/vulnerable/starlette``) would drop every
    pinned input row from the digest-pin section without any error — a silent
    omission of pin obligations. Here every tree entry is inspected explicitly:
    any symlink (final or parent component, alive or broken) or non-regular
    file inside the evidence tree is a controlled failure, never a silent row
    drop and never a victim-byte read.
    """
    rows: list[Path] = []

    def walk(dirpath: Path) -> None:
        for entry in sorted(dirpath.iterdir()):
            if entry.is_symlink():
                raise ValueError(
                    "evidence enumeration containment violation: symlink in artifact tree: "
                    + entry.relative_to(root).as_posix()
                )
            if entry.is_dir():
                walk(entry)
            elif entry.is_file():
                rows.append(entry)
            else:
                raise ValueError(
                    "evidence enumeration containment violation: non-regular artifact in tree: "
                    + entry.relative_to(root).as_posix()
                )

    try:
        if root.is_symlink() or not root.is_dir():
            raise ValueError("evidence enumeration containment violation: artifact root is not a real directory")
        walk(root)
    except PermissionError as exc:
        raise adj_common.InputPermissionError(f"artifact tree unreadable: {exc}") from exc
    return rows


def require_object_shape(obj: object, label: str, required: dict[str, type]) -> dict:
    """Fail-closed shape closure for report-builder evidence inputs.

    The report narrates a measurement-complete surface; a valid-JSON artifact of
    the wrong shape (null, list, or an object missing required members) must
    never produce an rc0 report — empty-object audits are not zero-finding
    measurements, and malformed evidence is a controlled failure. An empty
    *list* value for a list-typed member remains legitimate measurement data
    (a run may genuinely have zero findings); only absence or wrong type fails.
    """
    if not isinstance(obj, dict):
        raise ValueError(f"pinned evidence shape violation: {label} is not a JSON object")
    for key, kind in required.items():
        value = obj.get(key)
        if not isinstance(value, kind) or (kind is int and isinstance(value, bool)):
            raise ValueError(
                f"pinned evidence shape violation: {label} member {key!r} missing or not a {kind.__name__}"
            )
    return obj


def require_dict_rows(rows: list, label: str) -> None:
    """Nested list-member closure: every row the report subscripts must be an
    object — a null/string/list row is a controlled shape violation, never an
    uncaught TypeError/AttributeError."""
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            raise ValueError(f"pinned evidence shape violation: {label} row {index} is not a JSON object")


def validate_audit_nested_shape(audit: dict, label: str) -> None:
    """Member-level closure for the nested audit members the report consumes.

    The report narrates extraction/verification/file-level measurement surfaces
    derived from these members; wrong-shape valid JSON (null extraction_summary,
    null file_results, non-object finding entries) must fail closed with no
    report rather than crash with an uncaught AttributeError or produce a
    measurement-complete rc0 narrative. Only members the report actually
    consumes are validated — no broader schema normativity."""
    for index, finding in enumerate(audit["findings"]):
        if not isinstance(finding, dict):
            raise ValueError(
                f"pinned evidence shape violation: {label} findings entry {index} is not a JSON object"
            )
    extraction = audit.get("extraction_summary")
    if not isinstance(extraction, dict):
        raise ValueError(
            f"pinned evidence shape violation: {label} member 'extraction_summary' missing or not a dict"
        )
    if not isinstance(extraction.get("status"), str):
        raise ValueError(
            f"pinned evidence shape violation: {label} extraction_summary member 'status' missing or not a str"
        )
    for key in ("full_count", "partial_count", "failed_count"):
        value = extraction.get(key)
        if not isinstance(value, int) or isinstance(value, bool):
            raise ValueError(
                f"pinned evidence shape violation: {label} extraction_summary member {key!r} missing or not an int"
            )
    if not isinstance(audit.get("errors"), list):
        raise ValueError(
            f"pinned evidence shape violation: {label} member 'errors' missing or not a list"
        )
    file_results = audit.get("file_results")
    if not isinstance(file_results, list):
        raise ValueError(
            f"pinned evidence shape violation: {label} member 'file_results' missing or not a list"
        )
    for index, row in enumerate(file_results):
        if not isinstance(row, dict):
            raise ValueError(
                f"pinned evidence shape violation: {label} file_results row {index} is not a JSON object"
            )


def build_report(repo_root: Path) -> str:
    root = repo_root / ARTIFACT_ROOT
    manifest = require_object_shape(
        load_json(root / "target_manifest.json"), "target_manifest.json", {"toolchain": dict, "targets": list}
    )
    run_manifest = require_object_shape(
        load_json(root / "run_manifest.json"),
        "run_manifest.json",
        {
            "mumei_demo_commit": str,
            "started_at_utc": str,
            "completed_at_utc": str,
            "runs": list,
            "environment_checks": dict,
            "toolchain": dict,
        },
    )
    triage = require_object_shape(
        load_json(root / "triage_verdicts.json"),
        "triage_verdicts.json",
        {"rows": list, "positive_control_detection_state": str, "adjudication_state": str},
    )
    audits = {
        run_id: require_object_shape(
            load_json(root / f"{run_id}.audit.json"), f"{run_id}.audit.json", {"findings": list}
        )
        for run_id in RUN_IDS
    }
    for run_id in RUN_IDS:
        validate_audit_nested_shape(audits[run_id], f"{run_id}.audit.json")
    require_dict_rows(triage["rows"], "triage_verdicts.json rows")
    require_dict_rows(run_manifest["runs"], "run_manifest.json runs")
    # False exact-echo narrative prevention: the report claims the run_manifest
    # toolchain object is an exact echo of the pre-registered target manifest
    # toolchain object — verify the claim or fail closed rather than narrate it.
    if run_manifest["toolchain"] != manifest["toolchain"]:
        raise ValueError(
            "pinned evidence shape violation: run_manifest toolchain is not the exact echo "
            "of the target manifest toolchain the report narrates"
        )
    preregistration_doc = repo_root / "docs/analysis/2026-12-11-starlette-positive-control-preregistration.md"
    try:
        preregistration_doc_sha256 = sha256_path(preregistration_doc) if preregistration_doc.is_file() else "not-present-in-report-build-checkout"
    except PermissionError as exc:
        raise adj_common.InputPermissionError(f"pre-registration document unreadable: {exc}") from exc

    artifact_rows = []
    for path in enumerate_pinned_artifacts(root):
        rel = path.relative_to(root).as_posix()
        raw = adj_common.read_pinned_input_bytes(path)
        artifact_rows.append((rel, len(raw), hashlib.sha256(raw).hexdigest()))

    lines = [
        "# Starlette Form-Limit Positive-Control Audit Execution",
        "",
        "- **Status:** machine-surface measurement complete; independent human adjudication pending",
        "- **Cohort:** `starlette-form-limit-positive-control-2026-12-11`",
        "- **Pre-registration:** `docs/analysis/2026-12-11-starlette-positive-control-preregistration.md`",
        "- **Artifact root:** `proofs/oss_positive_control_starlette_form_limit`",
        "",
        "> **Evidence boundary:** Machine findings are not confirmed true positives.",
        "> Advisory metadata was used only for target selection/context. No automated",
        "> reviewer or producer self-review is treated as independent human adjudication.",
        "> Zero patched-run findings would not be proof of correctness and would not be",
        "> proof of defect absence. Results are limited to this one pinned control pair.",
        "",
        "## 1. Execution facts",
        "",
        f"- pre-registration merge commit: `{PREREGISTRATION_MERGE_COMMIT}`",
        f"- pre-registration document SHA-256 in the execution checkout: `{preregistration_doc_sha256}`",
        f"- pre-registered target manifest SHA-256: `{TARGET_MANIFEST_SHA256}`",
        f"- mumei-demo execution commit: `{run_manifest['mumei_demo_commit']}`",
        f"- started: `{run_manifest['started_at_utc']}`",
        f"- completed: `{run_manifest['completed_at_utc']}`",
        "- attempts: exactly one audit invocation per run; vulnerable first, patched second",
        "- external timeout: 600 seconds per audit process",
        "- nonzero process exit is operational failure surface; on the vulnerable run it prevents a machine-surface miss, and on the patched run it means the finding count is not a complete noise-surface count",
        "- `.mumei/execution-log.jsonl` was not vendored; it remained only in the ephemeral working directories and is not measurement evidence",
        "",
        "| run | order | exit | duration seconds | input dir |",
        "|---|---:|---:|---:|---|",
    ]
    for row in run_manifest["runs"]:
        lines.append(f"| `{row['run_id']}` | {row['order']} | {row['exit_code']} | {row['duration_seconds']} | `{row['input_dir']}` |")

    lines += [
        "",
        "Exact command invocations:",
    ]
    for row in run_manifest["runs"]:
        lines += [
            "",
            f"`{row['run_id']}`:",
            "",
            "```bash",
            row["command"],
            "```",
        ]

    lines += [
        "",
        "## 2. Environment and toolchain checks",
        "",
        "| check | value |",
        "|---|---|",
    ]
    for key, value in run_manifest["environment_checks"].items():
        lines.append(f"| `{key}` | `{str(value).lower()}` |")
    lines += [
        "",
        "Toolchain object in `run_manifest.json` is an exact echo of the pre-registered",
        "`target_manifest.json` toolchain object.",
        "",
        "## 3. Machine-surface counts recomputed from raw audit bytes",
        "",
        "| run | findings | evidence tier counts | verification basis counts | severity counts |",
        "|---|---:|---|---|---|",
    ]
    for run_id in RUN_IDS:
        findings = audits[run_id].get("findings", [])
        lines.append(
            f"| `{run_id}` | {len(findings)} | `{counter_text(count_key(findings, 'evidence_tier'))}` | "
            f"`{counter_text(count_key(findings, 'verification_basis'))}` | `{counter_text(count_key(findings, 'severity'))}` |"
        )

    lines += [
        "",
        "### 3.1 Canonical pre-adjudication bucket counts",
        "",
        "| run | positive-control candidates unconfirmed | unadjudicated machine findings | unsupported or inconclusive | environment or budget failure |",
        "|---|---:|---:|---:|---:|",
    ]
    for run_id in RUN_IDS:
        bucket_counts = Counter(row["bucket"] for row in triage["rows"] if row["run_id"] == run_id)
        candidate_count, unadjudicated_count, unsupported_count, environment_count = (
            bucket_counts[bucket] for bucket in CANONICAL_PRE_ADJUDICATION_BUCKETS
        )
        lines.append(
            f"| `{run_id}` | {candidate_count} | {unadjudicated_count} | {unsupported_count} | {environment_count} |"
        )

    candidate_rows = [row for row in triage["rows"] if row["run_id"] == RUN_IDS[0] and row["candidate_match"] is True]
    patched_rows = [row for row in triage["rows"] if row["run_id"] == RUN_IDS[1]]
    run_rows = {row["run_id"]: row for row in run_manifest["runs"]}
    vulnerable_audit = audits[RUN_IDS[0]]
    patched_audit = audits[RUN_IDS[1]]
    patched_complete = operational_surface_complete(patched_audit, run_rows[RUN_IDS[1]])
    if patched_complete:
        patched_count_note = "complete operational surface for the pinned machine output; not proof of correctness or defect absence"
    else:
        patched_count_note = "incomplete operational surface; not a complete noise-surface count"

    detection_explanation = None
    if triage["positive_control_detection_state"] == "inconclusive_environment_or_extraction":
        reasons = []
        if any(row["run_id"] == RUN_IDS[0] and row["bucket"] == "unsupported_or_inconclusive" for row in triage["rows"]):
            reasons.append("unsupported-or-inconclusive rows")
        if any(row["run_id"] == RUN_IDS[0] and row["bucket"] == "environment_or_budget_failure" for row in triage["rows"]):
            reasons.append("environment/budget failure rows")
        if not extraction_surface_complete(vulnerable_audit):
            reasons.append("incomplete extraction surface")
        if run_rows[RUN_IDS[0]].get("exit_code") != 0:
            reasons.append("nonzero vulnerable process exit")
        if not verification_conclusive_for_miss(vulnerable_audit):
            reasons.append("incomplete per-function verification surface")
        if reasons:
            detection_explanation = "; ".join(reasons)

    lines += [
        "",
        "## 4. Positive-control endpoint",
        "",
        f"- positive-control detection state: `{triage['positive_control_detection_state']}`",
        f"- adjudication state: `{triage['adjudication_state']}`",
        f"- vulnerable-run pre-registered machine candidates: {len(candidate_rows)}",
        f"- patched-run machine findings before human adjudication: {len(patched_rows)} ({patched_count_note})",
        "- patched-run final true/false-positive split after human adjudication: not established because independent human adjudication is pending",
    ]
    if detection_explanation is not None:
        lines.append(f"- detection-state explanation: vulnerable-run machine-surface miss classification is blocked by {detection_explanation}")
    lines += [
        "",
        "`candidate_unadjudicated` means at least one machine finding matched the pre-registered",
        "candidate-selection surface. It does not mean the semantic signature was confirmed.",
        "`missed_no_machine_candidate` would be a machine-surface miss for this pinned control,",
        "not proof that no defect exists. `inconclusive_environment_or_extraction` means",
        "environment/extraction/process/verification failure surfaces prevented a machine-surface",
        "miss classification.",
        "",
        "## 5. Extraction, verification, and failure surface",
        "",
        "| run | extraction status | extraction full/partial/failed | top-level errors | verification status | file verification statuses |",
        "|---|---|---:|---:|---|---|",
    ]
    for run_id in RUN_IDS:
        audit = audits[run_id]
        extraction = audit.get("extraction_summary") or {}
        epf = f"{extraction.get('full_count')}/{extraction.get('partial_count')}/{extraction.get('failed_count')}"
        errors = audit.get("errors", [])
        file_results = audit.get("file_results") if isinstance(audit.get("file_results"), list) else []
        file_statuses = sorted(str(row.get("verification_status")) for row in file_results if isinstance(row, dict))
        lines.append(
            f"| `{run_id}` | `{extraction.get('status')}` | {epf} | {len(errors) if isinstance(errors, list) else 'non-array'} | "
            f"`{audit.get('verification_status')}` | `{counter_text(Counter(file_statuses))}` |"
        )

    lines += [
        "",
        "### 5.1 Per-function verification surface",
        "",
        "| run | file | function verification status counts |",
        "|---|---|---|",
    ]
    for run_id in RUN_IDS:
        file_results = audits[run_id].get("file_results") if isinstance(audits[run_id].get("file_results"), list) else []
        for row in file_results:
            if not isinstance(row, dict):
                continue
            source_file = row.get("source_file")
            label = str(source_file).replace("\\", "/").rstrip("/").split("/")[-1] if isinstance(source_file, str) else "<missing>"
            lines.append(
                f"| `{run_id}` | `{label}` | `{counter_text(Counter(function_statuses(row.get('function_verification'))))}` |"
            )
    lines += [
        "",
        "Per-function counts are machine-surface completeness evidence only; a `refuted` status is not defect truth before independent human adjudication.",
        "",
        "## 6. Digest-pin section",
        "",
        "Every measurement count above is derived only from the raw artifacts below.",
        "",
        "| artifact | bytes | sha256 |",
        "|---|---:|---|",
    ]
    for rel, size, sha in artifact_rows:
        lines.append(f"| `{rel}` | {size} | `{sha}` |")

    lines += [
        "",
        "## 7. Deterministic offline recomputation",
        "",
        "From the repository root after this evidence is merged:",
        "",
        "```bash",
        f"python3 scripts/validate_starlette_positive_control_evidence.py {ARTIFACT_ROOT} --report {REPORT_PATH}",
        "```",
        "",
        "The validator checks the closed artifact set, exact operational shapes, input pins,",
        "command shape, process exit/duration surface, verification-status vocabulary and completeness,",
        "zero recorded LLM usage representation, absence of LLM-influenced extraction/evidence-tier indicators,",
        "candidate recomputation, pending human adjudication boundaries, secret-shaped tokens, and this",
        "report's digest/name/size pins.",
        "",
        "## 8. Non-establishment boundaries",
        "",
        "This report does not establish exploitability, deployment impact, CVSS correctness,",
        "runtime memory ceilings, wire behavior, production acceptance, general detection rate,",
        "correctness of the upstream patch, or semantic equivalence. The machine output is not",
        "confirmed truth without independent human adjudication. This is not proof of correctness",
        "and this is not proof of defect absence.",
        "",
    ]
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, default=REPORT_PATH)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        report = build_report(args.repo_root)
    except (ValueError, UnicodeDecodeError, KeyError, TypeError) as exc:
        # Malformed, wrong-shape, symlinked or non-regular pinned evidence is a
        # controlled failure with no report written — never an uncaught traceback,
        # never a silently shrunk digest-pin section.
        raise SystemExit(f"pinned evidence read/parse failure; no report written: {exc}") from None
    output = args.repo_root / args.output
    # Immutable evidence: the digest-pinned measurement report is written
    # once. Identical byte regeneration is tolerated (deterministic rebuild),
    # but differing bytes, a non-file target, or any symlink component are
    # fail-closed — an intentional update after re-measurement requires the
    # deliberate act of removing the previous report first.
    state = ec.write_bytes_once_or_identical(output, report.encode("utf-8"))
    print(output)
    if state == "identical":
        print("identical regeneration — bytes unchanged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
