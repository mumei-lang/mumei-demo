"""Build the digest-pinned Starlette positive-control execution report."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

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
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def count_key(findings: list[dict], key: str) -> Counter:
    return Counter(str(finding.get(key)) for finding in findings)


def counter_text(counter: Counter) -> str:
    if not counter:
        return "{}"
    return "{" + ", ".join(f"{key}: {counter[key]}" for key in sorted(counter)) + "}"


def build_report(repo_root: Path) -> str:
    root = repo_root / ARTIFACT_ROOT
    manifest = load_json(root / "target_manifest.json")
    run_manifest = load_json(root / "run_manifest.json")
    triage = load_json(root / "triage_verdicts.json")
    audits = {run_id: load_json(root / f"{run_id}.audit.json") for run_id in RUN_IDS}
    preregistration_doc = repo_root / "docs/analysis/2026-12-11-starlette-positive-control-preregistration.md"
    preregistration_doc_sha256 = sha256_path(preregistration_doc) if preregistration_doc.is_file() else "not-present-in-report-build-checkout"

    artifact_rows = []
    for path in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = path.relative_to(root).as_posix()
        artifact_rows.append((rel, len(path.read_bytes()), sha256_path(path)))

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
        lines.append(
            f"| `{run_id}` | {bucket_counts['positive_control_candidate_unconfirmed']} | "
            f"{bucket_counts['unadjudicated_machine_finding']} | {bucket_counts['unsupported_or_inconclusive']} | "
            f"{bucket_counts['environment_or_budget_failure']} |"
        )

    candidate_rows = [row for row in triage["rows"] if row["run_id"] == RUN_IDS[0] and row["candidate_match"] is True]
    patched_rows = [row for row in triage["rows"] if row["run_id"] == RUN_IDS[1]]
    lines += [
        "",
        "## 4. Positive-control endpoint",
        "",
        f"- positive-control detection state: `{triage['positive_control_detection_state']}`",
        f"- adjudication state: `{triage['adjudication_state']}`",
        f"- vulnerable-run pre-registered machine candidates: {len(candidate_rows)}",
        f"- patched-run machine findings before human adjudication: {len(patched_rows)}",
        "- patched-run final true/false-positive split after human adjudication: not established because independent human adjudication is pending",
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
    report = build_report(args.repo_root)
    output = args.repo_root / args.output
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(report, encoding="utf-8")
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
