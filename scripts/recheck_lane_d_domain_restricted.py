#!/usr/bin/env python3
"""Recheck Lane D domain-restricted classifications from frozen evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import tempfile
from pathlib import Path, PurePosixPath

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import run_lane_d_field_bench as bench  # noqa: E402


CORPUS_DIR = bench.ROOT / "lane_d"
VARIANTS = ("buggy", "fixed")
ORIGINS = ("buggy", "fixed", "intent")
CLASSIFICATIONS = ("discriminates", "vacuous_or_weak", "overstrict", "inconclusive")


class RecheckError(Exception):
    pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-dir", type=Path, required=True)
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    try:
        return sha256_bytes(path.read_bytes())
    except OSError as error:
        raise RecheckError(f"cannot read {path}: {error}") from error


def verify_evidence_sums(evidence_dir: Path) -> str:
    sums_path = evidence_dir / "SHA256SUMS"
    if sums_path.is_symlink() or not sums_path.is_file():
        raise RecheckError(f"missing evidence checksum index: {sums_path}")
    try:
        lines = sums_path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as error:
        raise RecheckError(f"cannot read evidence checksum index: {error}") from error
    if not lines:
        raise RecheckError("evidence SHA256SUMS is empty")

    seen = set()
    for line_number, line in enumerate(lines, start=1):
        if line.startswith("\\") or len(line) < 67 or line[64] != " " or line[65] not in (" ", "*"):
            raise RecheckError(f"malformed evidence SHA256SUMS line {line_number}")
        expected, relative_name = line[:64], line[66:]
        if not re.fullmatch(r"[0-9a-f]{64}", expected) or not relative_name:
            raise RecheckError(f"malformed evidence SHA256SUMS line {line_number}")
        relative = PurePosixPath(relative_name)
        if relative.is_absolute() or ".." in relative.parts or relative_name in seen:
            raise RecheckError(f"unsafe or duplicate evidence checksum path: {relative_name}")
        seen.add(relative_name)
        path = evidence_dir.joinpath(*relative.parts)
        if path.is_symlink() or not path.is_file():
            raise RecheckError(f"evidence checksum entry is missing or not a regular file: {relative_name}")
        actual = sha256_file(path)
        if actual != expected:
            raise RecheckError(f"evidence SHA256SUMS mismatch: {relative_name}")
    return sha256_file(sums_path)


def load_json(path: Path, label: str) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise RecheckError(f"cannot load {label}: {error}") from error
    if not isinstance(value, dict):
        raise RecheckError(f"{label} must be a JSON object")
    return value


def require_path(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise RecheckError(f"missing or invalid {label}: {path}")
    return path


def recorded_origin_status(results: dict, case_id: str, origin: str) -> tuple[bool, str | None]:
    if origin == "intent":
        intent_origin = results.get("intent_origin")
        rows = intent_origin.get("rows") if isinstance(intent_origin, dict) else None
        if not isinstance(rows, list):
            raise RecheckError(f"missing frozen intent transplant status for {case_id}")
        rows = [row for row in rows if isinstance(row, dict) and row.get("case_id") == case_id]
        if len(rows) != 1 or not isinstance(rows[0].get("transplantable"), bool):
            raise RecheckError(f"missing frozen intent transplant status for {case_id}")
        row = rows[0]
        reason = row.get("transplant_reason") or row.get("extract_failure_reason")
        if reason is not None and not isinstance(reason, str):
            raise RecheckError(f"invalid frozen intent transplant reason for {case_id}")
        return row["transplantable"], reason

    llm_arm = results.get("llm_arm")
    auto_mm = llm_arm.get("auto_mm") if isinstance(llm_arm, dict) else None
    discriminative_power = auto_mm.get("discriminative_power") if isinstance(auto_mm, dict) else None
    origins = discriminative_power.get(case_id) if isinstance(discriminative_power, dict) else None
    entry = origins.get(origin) if isinstance(origins, dict) else None
    if not isinstance(entry, dict) or entry.get("status") not in ("transplanted", "not_transplantable"):
        raise RecheckError(f"missing frozen transplant status for {case_id}/{origin}")
    reason = entry.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise RecheckError(f"invalid frozen transplant reason for {case_id}/{origin}")
    return entry["status"] == "transplanted", reason


def frozen_transplants(
    evidence_dir: Path, manifest: dict, results: dict,
) -> tuple[dict[tuple[str, str, str], str], dict[tuple[str, str], str]]:
    transplants = {}
    non_transplantable = {}
    for case in manifest.get("cases", []):
        if case.get("profile_expectation") != "in_profile":
            continue
        case_id = case["case_id"]
        projections = case.get("human_contracts", {})
        if not all(variant in projections for variant in VARIANTS):
            continue
        for origin in ORIGINS:
            generated_path = evidence_dir / "auto-mm" / "generated" / case_id / f"{origin}.mm"
            if not generated_path.exists() and not generated_path.is_symlink():
                continue
            require_path(generated_path, f"generated module for {case_id}/{origin}")
            generated_source = generated_path.read_text(encoding="utf-8")
            recorded_transplantable, recorded_reason = recorded_origin_status(results, case_id, origin)
            recomputed = {}
            for variant in VARIANTS:
                target_path = CORPUS_DIR / projections[variant]
                target = require_path(target_path, f"{variant} projection for {case_id}")
                recomputed[variant] = bench.transplant_contracts(
                    generated_source, target.read_text(encoding="utf-8"),
                )
            recomputed_transplantable = all(
                result["status"] == "transplanted" for result in recomputed.values()
            )
            if recorded_transplantable != recomputed_transplantable:
                recorded_status = "transplanted" if recorded_transplantable else "not_transplantable"
                recomputed_status = "transplanted" if recomputed_transplantable else "not_transplantable"
                raise RecheckError(
                    f"frozen and recomputed transplant status disagree for {case_id}/{origin}: "
                    f"recorded {recorded_status}, recomputed {recomputed_status}"
                )
            if not recorded_transplantable:
                reason = recorded_reason or next(
                    (result["reason"] for result in recomputed.values() if result["reason"]),
                    None,
                )
                if not reason:
                    raise RecheckError(f"missing frozen transplant reason for {case_id}/{origin}")
                non_transplantable[(case_id, origin)] = reason
                continue
            for variant, result in recomputed.items():
                if result["status"] != "transplanted":
                    raise RecheckError(
                        f"frozen transplant is no longer reproducible for {case_id}/{origin}/{variant}: "
                        f"{result['reason']}"
                    )
                relative = Path("auto-mm") / "transplanted" / case_id / f"from_{origin}_onto_{variant}.mm"
                frozen_path = require_path(evidence_dir / relative, f"frozen transplant {relative.as_posix()}")
                if frozen_path.read_bytes() != result["transplanted_source"].encode("utf-8"):
                    raise RecheckError(
                        f"frozen transplant bytes differ from recomputed source: {relative.as_posix()}"
                    )
                transplants[(case_id, origin, variant)] = result["transplanted_source"]
    return transplants, non_transplantable


def verify_frozen_outcomes(evidence_dir: Path, results: dict, transplants: dict, mumei_bin: Path,
                           workspace: Path) -> dict[tuple[str, str, str], str]:
    verified = {}
    verification_index = 0

    def verify(case_id: str, origin: str, variant: str, expected: str) -> None:
        nonlocal verification_index
        relative = Path("auto-mm") / "transplanted" / case_id / f"from_{origin}_onto_{variant}.mm"
        module_path = require_path(evidence_dir / relative, f"frozen unrestricted module {relative.as_posix()}")
        work = workspace / f"frozen-verify-{verification_index}"
        verification_index += 1
        work.mkdir(parents=True)
        module = bench.verify_modules(
            [module_path], work, bench.child_environment(work, mumei_bin), workspace,
            mumei_bin, "not_produced", report_parse_errors=True,
        )["modules"][0]
        actual = module["result"]["outcome"]
        if actual != expected:
            raise RecheckError(
                f"frozen unrestricted outcome mismatch for {case_id}/{origin}/{variant}: "
                f"recorded {expected}, verified {actual}"
            )
        verified[(case_id, origin, variant)] = actual

    code_origins = results.get("llm_arm", {}).get("auto_mm", {}).get("discriminative_power", {})
    for case_id, origins in code_origins.items():
        for origin in ("buggy", "fixed"):
            entry = origins.get(origin)
            if not isinstance(entry, dict) or entry.get("status") != "transplanted":
                continue
            targets = entry.get("targets", {})
            for variant in VARIANTS:
                target = targets.get(variant)
                if not isinstance(target, dict) or not isinstance(target.get("result"), dict):
                    raise RecheckError(f"missing frozen code-origin status for {case_id}/{origin}/{variant}")
                verify(case_id, origin, variant, target["result"].get("outcome"))

    for row in results.get("intent_origin", {}).get("rows", []):
        if not row.get("transplantable"):
            continue
        case_id = row["case_id"]
        for variant in VARIANTS:
            verify(case_id, "intent", variant, row[f"{variant}_status"])
    for key in transplants:
        if key not in verified:
            raise RecheckError(f"missing frozen unrestricted outcome in JSON for {key[0]}/{key[1]}/{key[2]}")
    return verified


def restricted_requires(source: str) -> str | None:
    atoms = bench.projection_atoms(source)
    if len(atoms) != 1:
        raise RecheckError("restricted module does not contain exactly one plain atom")
    clause = atoms[0]["clauses"].get("requires")
    if clause is None:
        return None
    start, end = clause
    return source[start:end].strip()


def classification_summary(rows: list[dict], result_key: str) -> dict:
    counts = {classification: 0 for classification in CLASSIFICATIONS}
    for row in rows:
        counts[row[result_key]["classification"]] += 1
    discriminating = [
        row["case_id"] for row in rows
        if row[result_key]["classification"] == "discriminates"
    ]
    return {
        "classification_counts": counts,
        "discriminating_count": len(discriminating),
        "discriminating_case_ids": discriminating,
    }


def run_recheck(evidence_dir: Path, mumei_bin: Path, output_dir: Path) -> dict:
    evidence_dir = evidence_dir.absolute()
    mumei_bin = mumei_bin.absolute()
    output_dir = output_dir.absolute()
    if output_dir.is_symlink() or (output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir()))):
        raise RecheckError("--output-dir must not exist or must be an empty directory")
    if not evidence_dir.is_dir():
        raise RecheckError(f"evidence directory does not exist: {evidence_dir}")

    sums_sha256 = verify_evidence_sums(evidence_dir)
    evidence_json_path = require_path(evidence_dir / "lane-d-intent-origin.json", "frozen evidence JSON")
    results = load_json(evidence_json_path, "frozen evidence JSON")
    toolchain = results.get("toolchain", {})
    if not isinstance(toolchain, dict):
        raise RecheckError("frozen evidence toolchain block is missing")
    require_path(mumei_bin, "Mumei binary")
    mumei_sha256 = sha256_file(mumei_bin)
    if mumei_sha256 != toolchain.get("mumei_binary_sha256"):
        raise RecheckError("Mumei binary SHA256 does not match the frozen toolchain pin")

    manifest_path = require_path(CORPUS_DIR / "manifest.json", "Lane D corpus manifest")
    manifest_sha256 = sha256_file(manifest_path)
    if manifest_sha256 != toolchain.get("corpus_manifest_sha256"):
        raise RecheckError("Lane D manifest SHA256 does not match the frozen toolchain pin")
    manifest = load_json(manifest_path, "Lane D corpus manifest")

    transplants, non_transplantable = frozen_transplants(evidence_dir, manifest, results)
    with tempfile.TemporaryDirectory(prefix="lane-d-domain-recheck-") as temporary:
        workspace = Path(temporary)
        unrestricted = verify_frozen_outcomes(evidence_dir, results, transplants, mumei_bin, workspace)
        output_dir.mkdir(parents=True, exist_ok=True)
        output_rows = []
        case_ids = [case["case_id"] for case in manifest.get("cases", [])]
        cases_by_id = {case["case_id"]: case for case in manifest.get("cases", [])}
        for case_id in case_ids:
            if not any(key[0] == case_id for key in transplants) and not any(
                key[0] == case_id for key in non_transplantable
            ):
                continue
            projection_sources = {}
            projection_sha256 = {}
            for variant in VARIANTS:
                target_path = CORPUS_DIR / cases_by_id[case_id]["human_contracts"][variant]
                target = require_path(target_path, f"{variant} projection for {case_id}")
                target_bytes = target.read_bytes()
                projection_sha256[variant] = sha256_bytes(target_bytes)
                projection_sources[variant] = target_bytes.decode("utf-8")
            for origin in ORIGINS:
                if (case_id, origin, "buggy") not in transplants:
                    reason = non_transplantable.get((case_id, origin))
                    if reason is None:
                        continue
                    output_rows.append({
                        "case_id": case_id,
                        "origin": origin,
                        "projection_sha256": projection_sha256,
                        "unrestricted": {
                            "buggy": None,
                            "fixed": None,
                            "classification": "inconclusive",
                        },
                        "domain_restricted": {
                            "status": "not_transplantable",
                            "reason": reason,
                            "classification": "inconclusive",
                        },
                        "restricted_requires": None,
                    })
                    continue
                restricted_sources = {}
                targets = {}
                for variant in VARIANTS:
                    restricted = bench.restrict_to_projection_domain(
                        transplants[(case_id, origin, variant)], projection_sources[variant],
                    )
                    if restricted["status"] != "transplanted":
                        raise RecheckError(
                            f"cannot restrict {case_id}/{origin}/{variant} to projection domain: "
                            f"{restricted['reason']}"
                        )
                    restricted_sources[variant] = restricted["transplanted_source"]
                    module_path = output_dir / "modules" / case_id / f"from_{origin}_onto_{variant}.mm"
                    bench.write_source(module_path, restricted_sources[variant])
                    work = workspace / f"restricted-verify-{len(output_rows)}-{variant}"
                    work.mkdir(parents=True)
                    module = bench.verify_modules(
                        [module_path], work, bench.child_environment(work, mumei_bin), workspace,
                        mumei_bin, "not_produced", report_parse_errors=True,
                    )["modules"][0]
                    targets[variant] = module["result"]["outcome"]
                restricted_classification = bench.classify_discrimination(
                    targets["buggy"], targets["fixed"],
                )
                unrestricted_statuses = {
                    variant: unrestricted[(case_id, origin, variant)] for variant in VARIANTS
                }
                unrestricted_classification = bench.classify_discrimination(
                    unrestricted_statuses["buggy"], unrestricted_statuses["fixed"],
                )
                row = {
                    "case_id": case_id,
                    "origin": origin,
                    "projection_sha256": projection_sha256,
                    "unrestricted": {
                        "buggy": unrestricted_statuses["buggy"],
                        "fixed": unrestricted_statuses["fixed"],
                        "classification": unrestricted_classification,
                    },
                    "domain_restricted": {
                        "buggy": targets["buggy"],
                        "fixed": targets["fixed"],
                        "classification": restricted_classification,
                    },
                    "restricted_requires": restricted_requires(restricted_sources["fixed"]),
                }
                output_rows.append(row)

        code_rows = [row for row in output_rows if row["origin"] in ("buggy", "fixed")]
        intent_rows = [row for row in output_rows if row["origin"] == "intent"]
        summary = {
            "code_origin": {
                source_origin: {
                    "unrestricted": classification_summary(
                        [row for row in code_rows if row["origin"] == source_origin], "unrestricted",
                    ),
                    "domain_restricted": classification_summary(
                        [row for row in code_rows if row["origin"] == source_origin], "domain_restricted",
                    ),
                }
                for source_origin in ("buggy", "fixed")
            },
            "intent_origin": {
                "unrestricted": classification_summary(intent_rows, "unrestricted"),
                "domain_restricted": classification_summary(intent_rows, "domain_restricted"),
            },
        }
        output = {
            "schema": "lane-d-domain-restricted/v1",
            "inputs": {
                "evidence_json_sha256": sha256_file(evidence_json_path),
                "evidence_sha256sums_sha256": sums_sha256,
                "mumei_binary_sha256": mumei_sha256,
                "corpus_manifest_sha256": manifest_sha256,
                "recheck_script_sha256": sha256_file(Path(__file__).resolve()),
                "runner_sha256": sha256_file(Path(bench.__file__).resolve()),
            },
            "rows": output_rows,
            "summary": summary,
        }
        output_path = output_dir / "domain-restricted.json"
        output_path.write_text(json.dumps(output, indent=2) + "\n", encoding="utf-8")
        checksum_lines = []
        for path in sorted(path for path in output_dir.rglob("*") if path.is_file()):
            if path == output_dir / "SHA256SUMS":
                continue
            checksum_lines.append(f"{sha256_file(path)}  {path.relative_to(output_dir).as_posix()}")
        (output_dir / "SHA256SUMS").write_text("\n".join(checksum_lines) + "\n", encoding="utf-8")
    return output


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        result = run_recheck(args.evidence_dir, args.mumei_bin, args.output_dir)
    except RecheckError as error:
        print(f"lane-d-domain-restricted recheck failed: {error}", file=sys.stderr)
        return 1
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"lane-d-domain-restricted recheck failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result["summary"], sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
