#!/usr/bin/env python3
"""Run a focused machine-TV benchmark matrix twice and compare repeat stability."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_machine_tv_runs as compare  # noqa: E402
import evidence_containment as ec  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
POSITIVE_CONTROLS = {
    "SOL01-D01": {
        "fixed": ("proven", "accepted"),
        "buggy": ("refuted", "source_refuted"),
    },
}


def run_benchmark(mumei_bin: str, output: Path, jobs: int, timeout: int) -> None:
    # The full 71-case corpus runs without --only filtering: per-case outcome
    # pinning needs every case, and the marginal cost over the legacy 10-case
    # matrix is about a minute of parallelism-adjusted CI time.
    cmd = [sys.executable, str(REPO_ROOT / "scripts/run_machine_tv_bench.py"), "--mumei-bin", mumei_bin,
           "--output", str(output), "--jobs", str(jobs), "--timeout", str(timeout)]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"machine-TV benchmark failed for {output.name}: {proc.stderr.strip() or proc.stdout.strip()}")


def false_acceptances(report: dict) -> int:
    total = 0
    for case in report.get("cases", []):
        for variant in ("buggy", "fixed"):
            slot = case.get(variant, {})
            if slot.get("z3", {}).get("outcome") == "refuted" and slot.get("native", {}).get("outcome") == "accepted":
                total += 1
    return total


def positive_control_failures(report: dict, label: str) -> list[str]:
    failures = []
    cases = {case.get("id"): case for case in report.get("cases", []) if isinstance(case, dict)}
    for case_id, variants in POSITIVE_CONTROLS.items():
        case = cases.get(case_id)
        if case is None:
            failures.append(f"{label} positive control {case_id} is missing")
            continue
        for variant, (source_outcome, native_outcome) in variants.items():
            slot = case.get(variant, {})
            actual_source = slot.get("z3", {}).get("outcome")
            actual_native = slot.get("native", {}).get("outcome")
            if actual_source == "refuted" and actual_native == "accepted":
                continue
            if actual_source != source_outcome or actual_native != native_outcome:
                failures.append(
                    f"{label} positive control {case_id} {variant} is "
                    f"source={actual_source}/native={actual_native}, "
                    f"expected source={source_outcome}/native={native_outcome}"
                )
    return failures


PINS_PATH = REPO_ROOT / "scripts/machine_tv_stability_pins.json"


def load_pins(path: Path = PINS_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def pin_failures(report: dict, pins: dict, label: str) -> list[str]:
    """Compare exact per-case outcome tuples and aggregate counts against the pins.

    A mismatch is a verdict-affecting regression or environment drift, never
    noise to re-pin blindly: the pins file records how unstable cases must be
    handled. Cases listed in ``unpinned_cases`` are skipped per-case but still
    counted in the aggregate expectations.
    """
    failures = []
    cases = {case.get("id"): case for case in report.get("cases", []) if isinstance(case, dict)}
    pinned = pins.get("cases", {})
    unpinned = pins.get("unpinned_cases", {})
    missing = sorted(case_id for case_id in pinned if case_id not in cases)
    if missing:
        failures.append(f"{label} missing {len(missing)} pinned cases: {missing[:5]}")
    for case_id in sorted(pinned):
        if case_id in unpinned or case_id not in cases:
            continue
        case = cases[case_id]
        for variant in ("buggy", "fixed"):
            expected = pinned[case_id][variant]
            slot = case.get(variant, {})
            actual = [slot.get("z3", {}).get("outcome"), slot.get("native", {}).get("outcome")]
            if actual != expected:
                failures.append(
                    f"{label} pin mismatch {case_id} {variant}: "
                    f"source={actual[0]}/native={actual[1]}, "
                    f"pinned source={expected[0]}/native={expected[1]}"
                )
    aggregate = pins.get("aggregate", {})
    for variant, key in (("fixed", "fixed_native"), ("buggy", "buggy_native")):
        expected_counts = aggregate.get(key, {})
        if not expected_counts:
            continue
        actual_counts: dict[str, int] = {}
        for case in cases.values():
            outcome = case.get(variant, {}).get("native", {}).get("outcome")
            if outcome is not None:
                actual_counts[outcome] = actual_counts.get(outcome, 0) + 1
        for outcome, expected in sorted(expected_counts.items()):
            actual = actual_counts.get(outcome, 0)
            if actual != expected:
                failures.append(
                    f"{label} aggregate {variant} {outcome}: {actual}, pinned {expected}"
                )
    return failures


def changed_transitions(counts: dict) -> dict:
    return {
        transition: count
        for transition, count in counts.items()
        if transition.split("->", 1)[0] != transition.split("->", 1)[1]
    }


def stability_failures(diff: dict, base: dict, repeat: dict, pins: dict | None = None) -> list[str]:
    summary = diff["summary"]
    failures = []
    toolchain = summary.get("toolchain_identity", {})
    if toolchain and not toolchain.get("matches"):
        if toolchain.get("unavailable"):
            failures.append("toolchain identity unavailable: " + ",".join(toolchain["unavailable"]))
        else:
            failures.append("toolchain identity changed: " + ",".join(toolchain.get("changed_fields") or ["unknown"]))
    if summary.get("input_changes"):
        failures.append("input identity changed between repeats")
    if summary.get("missing_in_base") or summary.get("missing_in_repeat"):
        failures.append("case presence changed between repeats")
    outcome_transitions = changed_transitions(summary.get("outcome_transitions", {}))
    group_transitions = changed_transitions(summary.get("unresolved_group_transitions", {}))
    if outcome_transitions:
        failures.append(f"outcome transitions: {outcome_transitions}")
    if group_transitions:
        failures.append(f"unresolved-group transitions: {group_transitions}")
    if summary.get("diagnostic_changes"):
        failures.append(f"diagnostic changes: {summary['diagnostic_changes']}")
    if summary.get("stage_result_changes"):
        failures.append(f"stage result changes: {summary['stage_result_changes']}")
    for label, report in (("base", base), ("repeat", repeat)):
        count = false_acceptances(report)
        if count:
            failures.append(f"{label} false acceptance count is {count}")
        failures.extend(positive_control_failures(report, label))
        if pins is not None:
            failures.extend(pin_failures(report, pins, label))
    return failures


def variant_counts(report: dict) -> dict:
    return {variant: report["summary"]["native"][variant]["outcomes"] for variant in ("buggy", "fixed")}


def timing_only_stage_changes(diff: dict) -> int:
    total = 0
    for item in diff.get("stage_changes", []):
        differences = item.get("stage_differences", {})
        if all(slot.get("base_status") == slot.get("repeat_status") for slot in differences.values()):
            total += len(differences)
    return total


def summary_text(diff: dict, failures: list[str]) -> str:
    summary = diff["summary"]
    lines = [
        "# Machine-TV repeat stability",
        "",
        "Focused repeat smoke only; not a proof grade, unified verdict, or full benchmark replacement.",
        "",
        f"- Cases compared: {summary['cases_compared']}",
        f"- Outcome transitions: {summary['outcome_transitions'] or '{}'}",
        f"- Unresolved-group transitions: {summary['unresolved_group_transitions'] or '{}'}",
        f"- Diagnostic changes: {summary.get('diagnostic_changes', 0)}",
        f"- Stage-result changes: {summary['stage_result_changes']}",
        f"- Timing-only stage differences: {timing_only_stage_changes(diff)}",
        f"- Toolchain identity matches: {summary.get('toolchain_identity', {}).get('matches')}",
        f"- Stability failures: {len(failures)}",
    ]
    return "\n".join(lines) + "\n"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", required=True, help="mumei binary used for both repeat runs")
    parser.add_argument("--output-dir", type=Path, default=REPO_ROOT / "reports/machine-tv-stability",
                        help="repeat report, diff, and summary output directory")
    parser.add_argument("--jobs", type=int, default=4, help="cases run in parallel")
    parser.add_argument("--timeout", type=int, default=300, help="per-command timeout in seconds")
    return parser


def main(argv: list[str]) -> int:
    args = build_parser().parse_args(argv)
    if args.jobs < 1 or args.timeout < 1:
        print("--jobs and --timeout must be positive", file=sys.stderr)
        return 2
    # Coherent regenerable diagnostic tree: lexicalize (never .resolve(),
    # which erases symlink identity), preflight closure before any child
    # benchmark invocation, build all four files in one private staging
    # sibling, then controlled replacement. A machinery failure discards
    # staging and leaves the previous final tree byte-for-byte untouched;
    # completed diagnostics (even with stability failures) publish the
    # complete tree, preserving current useful behavior.
    output_dir = Path(os.path.abspath(args.output_dir))
    problem = ec.output_root_problem(output_dir)
    if problem is not None:
        print(f"machine-TV stability check failed: output root closure refused: {problem}", file=sys.stderr)
        return 1
    staging = ec.make_staging_dir(output_dir)
    base_path = staging / "machine_tv_base.json"
    repeat_path = staging / "machine_tv_repeat.json"
    diff_path = staging / "machine_tv_diff.json"
    summary_path = staging / "summary.md"
    try:
        pins = load_pins()
        run_benchmark(args.mumei_bin, base_path, args.jobs, args.timeout)
        run_benchmark(args.mumei_bin, repeat_path, args.jobs, args.timeout)
        base, repeat = compare.load_report(base_path), compare.load_report(repeat_path)
        diff = compare.compare_reports(base, repeat)
        ec.atomic_write_bytes(diff_path, (json.dumps(diff, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        failures = stability_failures(diff, base, repeat, pins)
        ec.atomic_write_bytes(summary_path, summary_text(diff, failures).encode("utf-8"))
    except (OSError, RuntimeError, ValueError, json.JSONDecodeError,
            ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        print(f"machine-TV stability check failed: {exc}", file=sys.stderr)
        return 1
    try:
        ec.replace_tree_with_staging(staging, output_dir)
    except (OSError, ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        print(f"machine-TV stability check failed: output publication refused: {exc}", file=sys.stderr)
        return 1
    print(json.dumps({
        "pinned_cases": len(pins.get("cases", {})),
        "cases_compared": diff["summary"]["cases_compared"],
        "base": variant_counts(base),
        "repeat": variant_counts(repeat),
        "outcome_transitions": diff["summary"]["outcome_transitions"],
        "unresolved_group_transitions": diff["summary"]["unresolved_group_transitions"],
        "diagnostic_changes": diff["summary"].get("diagnostic_changes", 0),
        "stage_result_changes": diff["summary"]["stage_result_changes"],
        "timing_only_stage_differences": timing_only_stage_changes(diff),
        "toolchain_identity": diff["summary"].get("toolchain_identity"),
        "false_acceptances": {"base": false_acceptances(base), "repeat": false_acceptances(repeat)},
        "failures": failures,
    }, indent=2, ensure_ascii=False))
    print(f"Wrote {output_dir}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
