#!/usr/bin/env python3
"""Analyze and render the pre-registered prompt-round-3 measurement.

The report recomputes statistics from vendored artifact bytes after checking
their sha256/byte pins. It never trusts the convenience metrics copied into the
measurement manifest. Offline antecedent-vacuity mutation reports are generated
only after confirming that the current tracked checkout exactly matches the
measurement commit and that the verifier/Z3 bytes match the measurement pins;
those reports are mechanistic evidence only.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent


def _load_script(name: str):
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SCRIPT_DIR / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


round3 = _load_script("run_prompt_round3")

SCHEMA = "mumei-demo.prompt-round3-analysis/v0"
BOOTSTRAP_RESAMPLES = 10000
BOOTSTRAP_SEED = 0
EXIT_TARGET_PER_ROUND = 1.0
CASE_COUNT = 71
GUARDRAIL_MAX_REGRESSION = 2.0
MUTATION_TIMEOUT_SECONDS = 30
READING_DESCRIPTIONS = {
    "not_established_incomplete_measurement": "the pre-registered ten paired rounds are incomplete, so no inferential reading is established",
    "mixed_outcome_guardrail_broken": "mixed outcome: the both_right guardrail is broken, so this is never a success claim",
    "intervention_backfired": "the paired interval establishes increased false acceptance under the intervention",
    "exit_target_met_reduction_supported": "the exit target is met and the paired interval supports additional reduction over control",
    "exit_target_met_effect_not_established": "the numerical exit target is met, but the intervention effect over control is not established",
    "reduction_supported_exit_target_not_met": "reduction over control is supported, but the exit target is not met",
    "no_additional_reduction_exit_target_not_met": "no additional reduction claim and the exit target is not met",
}


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def write_text_once(path: Path, text: str) -> None:
    round3.write_bytes_once(path, text.encode())


def inside(base: Path, relative: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise ValueError(f"unsafe evidence-relative path: {relative!r}")
    root = base.resolve()
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"evidence path escapes the evidence directory: {relative!r}")
    return path


def check_pin(path: Path, pin: dict, label: str) -> dict:
    if not isinstance(pin, dict) or not isinstance(pin.get("sha256"), str) or not type(pin.get("bytes")) is int:
        raise ValueError(f"{label}: missing digest/byte pin")
    actual = round3.pin_file(path)
    if actual["sha256"] != pin["sha256"] or actual["bytes"] != pin["bytes"]:
        raise ValueError(f"{label}: vendored bytes do not match the manifest pin")
    return {**actual, "path": pin.get("path") or path.name}


def percentile(sorted_values: list[float], q: float) -> float:
    if not sorted_values:
        raise ValueError("percentile of empty population")
    rank = (len(sorted_values) - 1) * q / 100.0
    lower = int(rank)
    upper = min(lower + 1, len(sorted_values) - 1)
    fraction = rank - lower
    return sorted_values[lower] * (1 - fraction) + sorted_values[upper] * fraction


def bootstrap_interval(differences: list[float], resamples: int = BOOTSTRAP_RESAMPLES, seed: int = BOOTSTRAP_SEED) -> list[float]:
    if not differences:
        return [None, None]
    rng = random.Random(seed)
    means = []
    for _ in range(resamples):
        means.append(sum(rng.choice(differences) for _ in differences) / len(differences))
    means.sort()
    return [percentile(means, 2.5), percentile(means, 97.5)]


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def artifact_rows(path: Path) -> list[dict]:
    doc = round3.load_strict_json(path)
    return doc["runs"][0]


def count_positive_guarded_cases(rows: list[dict]) -> int:
    total = 0
    for row in rows:
        evidence = row.get("domain_evidence")
        if not isinstance(evidence, list):
            continue
        if any(isinstance(item, dict) and item.get("kind") == "guarded_ensures_exclusion"
               and item.get("consequence_is_positive_ok") is True for item in evidence):
            total += 1
    return total


def outcome_metrics(rows: list[dict]) -> dict:
    return {
        "raw_false_acceptance": sum(isinstance(row.get("buggy"), dict) and row["buggy"].get("outcome") == "proven" for row in rows),
        "both_right": sum(isinstance(row.get("buggy"), dict) and isinstance(row.get("fixed"), dict)
                          and row["buggy"].get("outcome") == "refuted" and row["fixed"].get("outcome") == "proven"
                          for row in rows),
        "positive_guarded_ensures_cases": count_positive_guarded_cases(rows),
    }


def git_text(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise ValueError(f"git {' '.join(args)} failed")
    return result.stdout.strip()


def require_measurement_source_commit(manifest: dict) -> None:
    configuration = manifest.get("configuration", {})
    expected = configuration.get("mumei_demo_commit")
    current = git_text("rev-parse", "HEAD")
    dirty = bool(git_text("status", "--porcelain", "--untracked-files=no"))
    if current != expected or dirty:
        raise ValueError("offline mutation analysis requires the exact clean measurement commit")
    actual = round3.source_configuration()
    for key in ("mumei_demo_commit", "case_count", "corpus_sha256", "case_ids"):
        if actual.get(key) != configuration.get(key):
            raise ValueError("current source corpus configuration does not match the measurement pin")


def require_mutation_verifier(manifest: dict, mumei_bin: str) -> dict:
    resolved = Path(shutil.which(mumei_bin) or mumei_bin).resolve()
    if not resolved.is_file() or not os.access(resolved, os.X_OK):
        raise ValueError("offline mutation verifier binary is missing or not executable")
    expected = manifest.get("verifier") or {}
    expected_digest = expected.get("binary_sha256")
    actual_digest = round3.file_sha256(resolved)
    if not isinstance(expected_digest, str) or actual_digest != expected_digest:
        raise ValueError("offline mutation verifier bytes do not match the measurement pin")
    z3 = round3.z3_configuration(resolved)
    expected_z3 = (expected.get("z3") or {}).get("sha256")
    if expected_z3 is not None and z3.get("sha256") != expected_z3:
        raise ValueError("offline mutation Z3 library bytes do not match the measurement pin")
    return {"path": str(resolved), "binary_sha256": actual_digest, "z3": z3}


def aggregate_antecedent_vacuity(report: dict) -> dict:
    counts = {"survived": 0, "killed": 0, "invalid": 0}
    for case in report.get("cases") or []:
        for row in case.get("rows") or []:
            if row.get("op") != "antecedent-vacuity":
                continue
            outcome = row.get("outcome")
            if outcome in counts:
                counts[outcome] += 1
    return counts


def run_mutation_report(artifact: Path, output: Path, mumei_bin: str, timeout: int) -> tuple[dict, dict, dict | None]:
    output.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable, "scripts/measure_negative_domain_mutation.py",
        "--results", str(artifact), "--mumei-bin", mumei_bin,
        "--timeout", str(timeout), "--output", str(output),
    ]
    completed = subprocess.run(command, cwd=REPO_ROOT, capture_output=True, check=False)
    stderr_pin = None
    if completed.stderr:
        stderr_path = output.with_name(output.name + ".stderr.bin")
        round3.write_bytes_once(stderr_path, completed.stderr)
        stderr_pin = round3.pin_file(stderr_path)
        stderr_pin["path"] = stderr_path.name
    if completed.returncode != 0:
        raise ValueError(f"offline mutation measurement failed for {artifact.name}")
    if not output.is_file():
        raise ValueError(f"offline mutation measurement produced no report for {artifact.name}")
    try:
        report = round3.load_strict_json(output)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"offline mutation report is not parseable for {artifact.name}: {type(exc).__name__}") from None
    if report.get("schema") != "mumei-demo.negative-domain-mutation-sensitivity/v0":
        raise ValueError(f"offline mutation report schema mismatch for {artifact.name}")
    if report.get("status") != "measured":
        raise ValueError(f"offline mutation report is not measured for {artifact.name}")
    if report.get("benchmark_digest") != round3.file_sha256(artifact):
        raise ValueError(f"offline mutation report input digest mismatch for {artifact.name}")
    limits = report.get("limits") or {}
    if limits.get("verify_timeout_seconds") != timeout or limits.get("max_mutants_per_case") != 24:
        raise ValueError(f"offline mutation report limits do not match the pre-registration for {artifact.name}")
    return report, round3.pin_file(output), stderr_pin


def load_measurement(evidence_dir: Path) -> tuple[dict, list[dict], dict]:
    manifest_path = evidence_dir / "manifest.json"
    try:
        manifest = round3.load_strict_json(manifest_path)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"measurement manifest is not parseable: {type(exc).__name__}") from None
    if not isinstance(manifest, dict) or manifest.get("schema") != round3.SCHEMA:
        raise ValueError("measurement manifest schema mismatch")
    if manifest.get("status") != "completed":
        raise ValueError("measurement is not completed")
    if manifest.get("model") != round3.MODEL or manifest.get("temperature") != round3.TEMPERATURE:
        raise ValueError("measurement model or temperature does not match the pre-registration")
    if "strict_generation_temperature" in manifest and manifest["strict_generation_temperature"] is not True:
        raise ValueError("invalid strict generation temperature declaration")
    strict_temperature = manifest.get("strict_generation_temperature") is True
    if strict_temperature and not round3.bench.llm_only.is_zero_temperature(manifest["temperature"]):
        raise ValueError("strict generation temperature must be numeric 0")
    if manifest.get("endpoint_host") != "openrouter.ai" or manifest.get("expected_prompt_hashes") != round3.EXPECTED_PROMPT_HASHES:
        raise ValueError("measurement endpoint or prompt hashes do not match the pre-registration")
    rounds = manifest.get("rounds")
    if not isinstance(rounds, list) or len(rounds) != round3.ROUND_COUNT:
        raise ValueError("measurement does not contain exactly ten round entries")
    if [entry.get("round") if isinstance(entry, dict) else None for entry in rounds] != list(range(1, round3.ROUND_COUNT + 1)):
        raise ValueError("measurement round numbering is not the pre-registered 1..10 sequence")

    input_pins = {"manifest": {**round3.pin_file(manifest_path), "path": "manifest.json"}}
    preflight = manifest.get("preflight") or {}
    if not isinstance(preflight.get("metadata"), dict) or not isinstance(preflight.get("response_body"), dict):
        raise ValueError("completed measurement lacks pinned preflight metadata or raw response bytes")
    input_pins["preflight_metadata"] = check_pin(
        evidence_dir / "preflight" / "metadata.json", preflight["metadata"], "preflight metadata")
    input_pins["preflight_metadata"]["path"] = "preflight/metadata.json"
    input_pins["preflight_response_body"] = check_pin(
        evidence_dir / "preflight" / "response-body.bin", preflight["response_body"], "preflight response body")
    input_pins["preflight_response_body"]["path"] = "preflight/response-body.bin"
    try:
        preflight_metadata = round3.load_strict_json(evidence_dir / "preflight" / "metadata.json")
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise ValueError(f"preflight metadata bytes are not parseable: {type(exc).__name__}") from None
    if (preflight_metadata.get("status") != 200 or preflight_metadata.get("ok") is not True
            or "temperature" in (preflight_metadata.get("compatibility_dropped") or [])):
        raise ValueError("vendored preflight bytes do not establish a temperature-0 HTTP 200 probe")

    configuration = manifest.get("configuration") or {}
    expected_ids = configuration.get("case_ids")
    if configuration.get("case_count") != round3.EXPECTED_CASE_COUNT or not isinstance(expected_ids, list):
        raise ValueError("measurement manifest lacks the pinned 71-case corpus configuration")

    artifact_lookup = {}
    for entry in rounds:
        attempts = entry.get("attempts")
        if not isinstance(attempts, list) or not attempts or len(attempts) > 2:
            raise ValueError(f"round {entry.get('round')}: missing or excess attempts")
        for attempt_number, attempt in enumerate(attempts, 1):
            if not isinstance(attempt, dict):
                raise ValueError(f"round {entry.get('round')} attempt {attempt_number}: malformed attempt evidence")
            for arm in ("A", "B"):
                arm_result = attempt.get(arm)
                if not isinstance(arm_result, dict):
                    raise ValueError(f"round {entry.get('round')} attempt {attempt_number} arm {arm}: malformed arm evidence")
                for kind in ("artifact", "stdout", "stderr"):
                    pin = arm_result.get(kind)
                    if pin is None:
                        continue
                    if not isinstance(pin, dict):
                        raise ValueError(f"round {entry.get('round')} attempt {attempt_number} arm {arm}: malformed {kind} pin")
                    label = f"round {entry.get('round')} attempt {attempt_number} arm {arm} {kind}"
                    path = inside(evidence_dir, pin.get("path") or "")
                    checked = check_pin(path, pin, label)
                    key = f"round{entry.get('round'):02d}-attempt{attempt_number}-arm{arm}-{kind}"
                    input_pins[key] = {**checked, "path": pin["path"]}
                    if kind == "artifact":
                        artifact_lookup[(entry.get("round"), attempt_number, arm)] = {
                            "path": path, "pin": input_pins[key], "manifest_pin": pin,
                        }

    measured = []
    for entry in rounds:
        if entry.get("status") != "measured":
            continue
        attempts = entry["attempts"]
        attempt = attempts[-1]
        attempt_number = len(attempts)
        if attempt.get("operational_failure") is not False or any((attempt.get("arm_operational_failure") or {}).values()):
            raise ValueError(f"round {entry.get('round')}: measured round is inconsistent with operational failure")
        pair = {"round": entry.get("round"), "arms": {}}
        for arm in ("A", "B"):
            arm_result = attempt.get(arm)
            if (arm_result.get("operational_failure") is not False or arm_result.get("validation_problems") != []
                    or arm_result.get("returncode") != 0):
                raise ValueError(f"round {entry.get('round')} arm {arm}: measured round lacks clean conforming arm evidence")
            artifact = artifact_lookup.get((entry.get("round"), attempt_number, arm))
            if artifact is None:
                raise ValueError(f"round {entry.get('round')} arm {arm}: measured round lacks an artifact pin")
            path = artifact["path"]
            problems = round3.validate_artifact(path, arm, expected_ids, strict_temperature=strict_temperature)
            if problems:
                raise ValueError(f"round {entry.get('round')} arm {arm}: artifact validation failed: {problems[:2]}")
            rows = artifact_rows(path)
            pair["arms"][arm] = {"path": path, "pin": artifact["pin"], "rows": rows, "metrics": outcome_metrics(rows)}
        measured.append(pair)
    return manifest, measured, input_pins


def copy_input_evidence(evidence_dir: Path, output_dir: Path, input_pins: dict) -> None:
    for pin in input_pins.values():
        relative = pin.get("path")
        source = inside(evidence_dir, relative)
        copy_relative = f"measurement/{relative}"
        target = inside(output_dir, copy_relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        round3.write_bytes_once(target, source.read_bytes())
        copied = round3.pin_file(target)
        if copied["sha256"] != pin["sha256"] or copied["bytes"] != pin["bytes"]:
            raise ValueError(f"evidence copy digest mismatch: {relative}")
        pin["analysis_copy_path"] = copy_relative


def reading_rule(primary: dict, complete: bool) -> dict:
    if not complete:
        return {"code": "not_established_incomplete_measurement", "exit_target_met": None,
                "guardrail_holds": primary["guardrail_holds"], "reduction_supported": None}
    regression = primary["both_right_mean_regression"]
    b_mean = primary["armB_mean_raw_false_acceptance"]
    lower, upper = primary["paired_difference_bootstrap95"]
    reduction = lower > 0
    increase = upper < 0
    exit_met = b_mean <= EXIT_TARGET_PER_ROUND
    guardrail = regression <= GUARDRAIL_MAX_REGRESSION
    if not guardrail:
        code = "mixed_outcome_guardrail_broken"
    elif increase:
        code = "intervention_backfired"
    elif exit_met:
        code = "exit_target_met_reduction_supported" if reduction else "exit_target_met_effect_not_established"
    elif reduction:
        code = "reduction_supported_exit_target_not_met"
    else:
        code = "no_additional_reduction_exit_target_not_met"
    return {"code": code, "exit_target_met": exit_met, "guardrail_holds": guardrail,
            "reduction_supported": reduction, "increase_established": increase}


def format_bool(value) -> str:
    if value is None:
        return "not_established"
    return "yes" if value else "no"


def format_float(value) -> str:
    if value is None:
        return "not_established"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return f"{value:.4g}"


def measurement_completed_date(manifest: dict) -> str:
    completed = manifest.get("completed_at")
    if not isinstance(completed, str):
        raise ValueError("completed measurement lacks a completion timestamp")
    try:
        return dt.date.fromisoformat(completed[:10]).isoformat()
    except ValueError:
        raise ValueError("completed measurement completion timestamp is malformed") from None


def render_markdown(analysis: dict) -> str:
    primary = analysis["primary"]
    reading = analysis["reading_rule"]
    mutation_verifier = analysis.get("mutation_verifier") or {}
    mutation_z3 = mutation_verifier.get("z3") or {}
    generation_call_count = primary["paired_rounds"] * analysis["configuration"]["case_count"] * 2
    strict_temperature_statement = (
        "- The strict generation client records `temperature: 0` for every request attempt in each measured case row."
        if generation_call_count else
        "- Strict generation was configured, but there are no measured case rows establishing request temperature."
    )
    lines = [
        f"# Prompt round 3 results ({analysis['measurement_completed_date']})",
        "",
        "Generated from the vendored measurement bytes by `scripts/report_prompt_round3.py`.",
        "This is a generation-quality measurement under two fixed prompts only; it is not semantic",
        "equivalence, correctness, extraction fidelity, adequacy, approval, productivity, or",
        "outcome-quality evidence.",
        "",
        f"Analysis status: `{analysis['status']}`.",
        "",
        "## Configuration",
        "",
        f"- mumei-demo commit: `{analysis['configuration']['mumei_demo_commit']}`",
        f"- corpus sha256: `{analysis['configuration']['corpus_sha256']}`; cases: {analysis['configuration']['case_count']}",
        f"- model: `{analysis['model']}`; endpoint host: `{analysis['endpoint_host']}`; temperature: {analysis['temperature']}",
        f"- prompt hashes: arm A `{analysis['expected_prompt_hashes']['A']}`, arm B `{analysis['expected_prompt_hashes']['B']}`",
        f"- verifier: `{analysis['verifier'].get('version')}`; binary sha256 `{analysis['verifier'].get('binary_sha256')}`",
        "",
        "## Provenance limitations",
        "",
        *([
            strict_temperature_statement,
            "  This is client-side evidence, not retained raw provider wire bytes. Response and request IDs are recorded",
            "  in the case rows when observed, with explicit `null` otherwise.",
        ] if analysis.get("strict_generation_temperature") else [
            "- `temperature: 0` is established from the fixed runner request configuration and preflight evidence,",
            f"  not from retained raw provider wire bytes for each of the {generation_call_count} generation calls. Per-generation",
            "  rows carry `llm_response_id`; provider `x-request-id` headers were absent (`llm_request_id: null`).",
        ]),
        "- Offline mutation report bytes do not embed verifier/Z3 identity. Their execution-environment binding is",
        f"  producer-generated `analysis.json` metadata: verifier binary sha256 `{mutation_verifier.get('binary_sha256')}`;",
        f"  Z3 `{mutation_z3.get('version')}` at `{mutation_z3.get('path')}` with sha256 `{mutation_z3.get('sha256')}`.",
        "",
        "## Primary results",
        "",
        "| metric per round | arm A control | arm B intervention |",
        "| --- | --- | --- |",
        f"| raw false acceptance | {primary['armA_raw_false_acceptance']} mean **{format_float(primary['armA_mean_raw_false_acceptance'])}** | {primary['armB_raw_false_acceptance']} mean **{format_float(primary['armB_mean_raw_false_acceptance'])}** |",
        f"| both_right | {primary['armA_both_right']} mean {format_float(primary['armA_mean_both_right'])} | {primary['armB_both_right']} mean {format_float(primary['armB_mean_both_right'])} |",
        "",
        f"Round-paired differences (A − B): {primary['paired_differences']}, mean {format_float(primary['paired_difference_mean'])},",
        f"bootstrap percentile interval (10,000 resamples, seed 0): **[{format_float(primary['paired_difference_bootstrap95'][0])}, {format_float(primary['paired_difference_bootstrap95'][1])}]**.",
        "",
        f"Guardrail mean regression (A − B both_right): **{format_float(primary['both_right_mean_regression'])}**;",
        f"exit target arm B mean raw-false-acceptance count ≤ {format_float(EXIT_TARGET_PER_ROUND)} "
        f"(the pre-registration's ≤ {EXIT_TARGET_PER_ROUND}/{CASE_COUNT} cases): **{format_bool(reading['exit_target_met'])}**.",
        "",
        f"Paired measured rounds: {primary['paired_rounds']}/10. Pre-registered reading: "
        f"`{reading['code']}` — {READING_DESCRIPTIONS[reading['code']]}.",
        "",
        "## Secondary mechanistic report",
        "",
        "Antecedent-vacuity mutation outcomes are report-only mechanistic evidence. Invalid/timeout",
        "mutants are not kills and do not rescue or downgrade the primary result.",
        f"Mutation-report status: `{analysis['mutation_report']}`.",
        "Mutation case selection is stratified and incomplete where a report's `cohort_coverage` marks a bucket",
        "as sampled; the table is not exhaustive case or bucket coverage.",
        "",
        "| round | arm A survived/killed/invalid | arm B survived/killed/invalid |",
        "| --- | --- | --- |",
    ]
    for row in analysis["rounds"]:
        mutation = row.get("mutation") or {}
        a = mutation.get("A") or {}
        b = mutation.get("B") or {}
        lines.append(
            f"| {row['round']} | {a.get('survived', 'n/a')}/{a.get('killed', 'n/a')}/{a.get('invalid', 'n/a')} | "
            f"{b.get('survived', 'n/a')}/{b.get('killed', 'n/a')}/{b.get('invalid', 'n/a')} |")
    lines += [
        "",
        "## Secondary syntactic report",
        "",
        "Counts are cases per round carrying at least one `guarded_ensures_exclusion` row with",
        "`consequence_is_positive_ok == true`; this is syntactic incidence, never proof of vacuity.",
        "",
        "| round | arm A cases | arm B cases |",
        "| --- | --- | --- |",
    ]
    for row in analysis["rounds"]:
        lines.append(f"| {row['round']} | {row['arms']['A']['metrics']['positive_guarded_ensures_cases']} | {row['arms']['B']['metrics']['positive_guarded_ensures_cases']} |")
    lines += [
        "",
        "## Digest pins",
        "",
        "| artifact | sha256 | bytes |",
        "| --- | --- | --- |",
    ]
    for name, pin in sorted(analysis["input_pins"].items()):
        lines.append(f"| `{pin.get('analysis_copy_path', pin['path'])}` | `{pin['sha256']}` | {pin['bytes']} |")
    if analysis.get("mutation_pins"):
        for name, pin in sorted(analysis["mutation_pins"].items()):
            lines.append(f"| `{pin['path']}` | `{pin['sha256']}` | {pin['bytes']} |")
    lines += [
        "",
        "Measurement-input bytes are copied under `measurement/` in this analysis output;",
        "mutation paths are relative to the same output directory. Verified byte-level facts are the",
        "digest-pinned artifacts. Statistics are recomputed from those bytes. Interpretation is",
        "limited to the fixed reading rules above.",
        "",
    ]
    return "\n".join(lines)


def execute(evidence_dir: Path, output_dir: Path, *, mumei_bin: str, timeout: int, run_mutation: bool = True) -> int:
    evidence_dir = evidence_dir.expanduser().resolve()
    output_dir = output_dir.expanduser().resolve()
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise FileExistsError(f"prompt-round3 analysis output path is not an empty directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest, measured, input_pins = load_measurement(evidence_dir)
    copy_input_evidence(evidence_dir, output_dir, input_pins)

    mutation_pins = {}
    mutation_by_round = {}
    mutation_verifier = None
    if run_mutation:
        require_measurement_source_commit(manifest)
        mutation_verifier = require_mutation_verifier(manifest, mumei_bin)
        for pair in measured:
            mutation_by_round[pair["round"]] = {}
            for arm in ("A", "B"):
                artifact = pair["arms"][arm]["path"]
                name = f"round{pair['round']:02d}-arm{arm}"
                output = output_dir / "mutation" / f"{name}.json"
                report, pin, stderr_pin = run_mutation_report(artifact, output, mutation_verifier["path"], timeout)
                pin["path"] = f"mutation/{name}.json"
                mutation_pins[name] = pin
                if stderr_pin is not None:
                    stderr_pin["path"] = f"mutation/{stderr_pin['path']}"
                    mutation_pins[f"{name}-stderr"] = stderr_pin
                mutation_by_round[pair["round"]][arm] = aggregate_antecedent_vacuity(report)

    rounds = []
    for pair in measured:
        row = {"round": pair["round"], "arms": {}}
        for arm in ("A", "B"):
            row["arms"][arm] = {
                "artifact": pair["arms"][arm]["pin"],
                "metrics": pair["arms"][arm]["metrics"],
            }
        if pair["round"] in mutation_by_round:
            row["mutation"] = mutation_by_round[pair["round"]]
        rounds.append(row)

    a_fa = [row["arms"]["A"]["metrics"]["raw_false_acceptance"] for row in rounds]
    b_fa = [row["arms"]["B"]["metrics"]["raw_false_acceptance"] for row in rounds]
    a_br = [row["arms"]["A"]["metrics"]["both_right"] for row in rounds]
    b_br = [row["arms"]["B"]["metrics"]["both_right"] for row in rounds]
    differences = [a - b for a, b in zip(a_fa, b_fa)]
    primary = {
        "paired_rounds": len(rounds),
        "armA_raw_false_acceptance": a_fa,
        "armB_raw_false_acceptance": b_fa,
        "armA_mean_raw_false_acceptance": mean(a_fa),
        "armB_mean_raw_false_acceptance": mean(b_fa),
        "armA_both_right": a_br,
        "armB_both_right": b_br,
        "armA_mean_both_right": mean(a_br),
        "armB_mean_both_right": mean(b_br),
        "paired_differences": differences,
        "paired_difference_mean": mean(differences),
        "paired_difference_bootstrap95": bootstrap_interval(differences),
        "both_right_mean_regression": (mean(a_br) - mean(b_br)) if a_br and b_br else None,
    }
    primary["guardrail_holds"] = (primary["both_right_mean_regression"] is not None
                                  and primary["both_right_mean_regression"] <= GUARDRAIL_MAX_REGRESSION)
    complete = len(rounds) == round3.ROUND_COUNT
    reading = reading_rule(primary, complete)

    if not complete:
        analysis_status = "incomplete_measurement"
    elif not run_mutation:
        analysis_status = "mutation_skipped_explicitly_incomplete"
    else:
        analysis_status = "complete"
    analysis = {
        "schema": SCHEMA,
        "generated_at": utc_now(),
        "measurement_completed_at": manifest.get("completed_at"),
        "measurement_completed_date": measurement_completed_date(manifest),
        "status": analysis_status,
        "model": manifest["model"],
        "endpoint_host": manifest["endpoint_host"],
        "temperature": manifest["temperature"],
        "configuration": manifest["configuration"],
        "verifier": manifest["verifier"],
        "expected_prompt_hashes": manifest["expected_prompt_hashes"],
        "input_pins": input_pins,
        "mutation_pins": mutation_pins,
        "mutation_report": "performed" if run_mutation else "skipped_explicitly_incomplete",
        "mutation_verifier": mutation_verifier,
        "rounds": rounds,
        "primary": primary,
        "measurement_round_statuses": [{"round": entry.get("round"), "status": entry.get("status"), "attempts": len(entry.get("attempts") or [])} for entry in manifest["rounds"]],
        "reading_rule": reading,
        "boundaries": {
            "generation_quality_only": True,
            "mutation_reports_mechanistic_only": True,
            "syntactic_incidence_not_vacuity_proof": True,
        },
    }
    if manifest.get("strict_generation_temperature") is True:
        analysis["strict_generation_temperature"] = True
    write_text_once(output_dir / "analysis.json", json.dumps(analysis, indent=2, sort_keys=True) + "\n")
    report_name = f"{analysis['measurement_completed_date']}-prompt-round3-results.md"
    write_text_once(output_dir / report_name, render_markdown(analysis))
    print(json.dumps({"schema": SCHEMA, "status": analysis["status"], "reading_rule": reading["code"],
                      "output_dir": str(output_dir), "report": report_name}, sort_keys=True))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True, help="round-3 measurement evidence directory")
    parser.add_argument("--output-dir", type=Path, required=True, help="empty write-once analysis output directory")
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN") or shutil.which("mumei"),
                        help="mumei binary for offline mutation analysis (default: $MUMEI_BIN, then mumei on PATH)")
    parser.add_argument("--skip-mutation", action="store_true",
                        help="validate/render primary evidence only; explicitly incomplete for the final measurement report")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.skip_mutation and not args.mumei_bin:
        raise SystemExit("mumei binary not found; pass --mumei-bin or set MUMEI_BIN")
    return execute(args.evidence_dir, args.output_dir, mumei_bin=args.mumei_bin,
                   timeout=MUTATION_TIMEOUT_SECONDS, run_mutation=not args.skip_mutation)


if __name__ == "__main__":
    raise SystemExit(main())
