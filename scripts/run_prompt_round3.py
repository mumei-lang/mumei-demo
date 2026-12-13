#!/usr/bin/env python3
"""Run the pre-registered prompt-round-3 contract measurement.

The runner keeps the round-2 control prompt and round-3 intervention prompt in
one harness commit, selected explicitly by `--contract-prompt-round`. It captures
provider preflight evidence before generation, runs interleaved paired arms in
separate git worktrees, vendors every round artifact bytes-first, and permits at
most one whole-round retry after an operational failure.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import ctypes
import datetime as dt
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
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


preflight = _load_script("capture_openrouter_preflight")
bench = _load_script("run_contract_bench")

SCHEMA = "mumei-demo.prompt-round3-run/v0"
MODEL = "openai/gpt-6-luna"
BASE_URL = "https://openrouter.ai/api/v1"
TEMPERATURE = 0
ROUND_COUNT = 10
EXPECTED_CASE_COUNT = 71
ARM_PROMPTS = {"A": 2, "B": 3}
EXPECTED_PROMPT_HASHES = {"A": "2c7a4b1d1b47d493", "B": "ae9f64c97089b8f0"}
RESULT_RELATIVE_PATH = Path("proofs/results") / f"llm-contract-{bench.llm_only.model_slug(MODEL)}.json"


def _reject_json_constant(value: str):
    raise ValueError(f"non-finite JSON constant {value}")


def _reject_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError("duplicate JSON object key")
        out[key] = value
    return out


def load_strict_json(path: Path):
    return json.loads(
        path.read_bytes().decode("utf-8"),
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_json_constant,
    )


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def pin_file(path: Path) -> dict:
    payload = path.read_bytes()
    return {"sha256": sha256_bytes(payload), "bytes": len(payload)}


def write_bytes_once(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as fh:
        fh.write(payload)


def write_manifest(path: Path, manifest: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n")
    tmp.replace(path)


def git_text(*args: str) -> str:
    result = subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed")
    return result.stdout.strip()


def source_configuration() -> dict:
    commit = git_text("rev-parse", "HEAD")
    dirty = bool(git_text("status", "--porcelain", "--untracked-files=no"))
    cases, errors = bench.load_cases()
    if errors:
        raise RuntimeError("contract corpus does not load cleanly")
    entries = sorted(
        ({"id": case["id"], "case_hash": case["case_hash"], "source_hash": case["source_hash"]} for case in cases),
        key=lambda entry: entry["id"],
    )
    corpus_digest = sha256_bytes(json.dumps(entries, sort_keys=True, separators=(",", ":")).encode())
    return {
        "mumei_demo_commit": commit,
        "mumei_demo_tracked_dirty": dirty,
        "case_count": len(cases),
        "corpus_sha256": corpus_digest,
        "case_ids": [entry["id"] for entry in entries],
    }


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verifier_configuration(mumei_bin: str) -> dict:
    resolved = shutil.which(mumei_bin) or mumei_bin
    binary = Path(resolved).resolve()
    identity = bench.verifier_identity(str(binary))
    return {
        **identity,
        "path": str(binary),
        "binary_sha256": file_sha256(binary) if binary.is_file() else None,
        "z3": z3_configuration(binary),
    }


def z3_version(path: Path) -> str | None:
    try:
        library = ctypes.CDLL(str(path))
        major = ctypes.c_uint()
        minor = ctypes.c_uint()
        build = ctypes.c_uint()
        revision = ctypes.c_uint()
        library.Z3_get_version(ctypes.byref(major), ctypes.byref(minor), ctypes.byref(build), ctypes.byref(revision))
        return f"{major.value}.{minor.value}.{build.value}.{revision.value}"
    except (OSError, AttributeError):
        return None


def z3_configuration(binary: Path) -> dict:
    try:
        result = subprocess.run(["ldd", str(binary)], capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {"path": None, "sha256": None, "version": None}
    z3_path = None
    for line in result.stdout.splitlines():
        if "libz3.so" not in line or "=>" not in line:
            continue
        candidate = line.split("=>", 1)[1].strip().split(" ", 1)[0]
        if candidate.startswith("/") and Path(candidate).is_file():
            z3_path = Path(candidate).resolve()
            break
    if z3_path is None:
        return {"path": None, "sha256": None, "version": None}
    return {"path": str(z3_path), "sha256": file_sha256(z3_path), "version": z3_version(z3_path)}


def validate_artifact(path: Path, arm: str, expected_case_ids: list[str], *,
                      strict_temperature: bool = False) -> list[str]:
    problems = []
    try:
        doc = load_strict_json(path)
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        return [f"artifact is not parseable JSON ({type(exc).__name__})"]
    if not isinstance(doc, dict):
        return ["artifact root is not an object"]
    if doc.get("schema") is not None and not isinstance(doc.get("schema"), str):
        problems.append("artifact schema field is malformed")
    if doc.get("arm") != "llm-contract":
        problems.append("artifact arm is not llm-contract")
    if doc.get("model") != MODEL:
        problems.append("artifact model does not match the pre-registration")
    if doc.get("prompt_hash") != EXPECTED_PROMPT_HASHES[arm]:
        problems.append(f"artifact prompt hash is not arm {arm}'s pinned hash")
    runs = doc.get("runs")
    if not isinstance(runs, list) or len(runs) != 1 or not isinstance(runs[0], list):
        return problems + ["artifact does not contain exactly one case list"]
    rows = runs[0]
    if len(rows) != EXPECTED_CASE_COUNT:
        problems.append(f"artifact has {len(rows)} cases, expected {EXPECTED_CASE_COUNT}")
    ids = sorted(row.get("id") if isinstance(row.get("id"), str) else "" for row in rows if isinstance(row, dict))
    if ids != sorted(expected_case_ids):
        problems.append("artifact case-id set does not match the pinned corpus")
    for row in rows:
        if not isinstance(row, dict):
            problems.append("artifact contains a non-object case row")
            continue
        for variant in ("buggy", "fixed"):
            if not isinstance(row.get(variant), dict):
                problems.append(f"{row.get('id')}: missing {variant} result object")
            elif str(row[variant].get("status", "")).startswith("verifier startup failed"):
                problems.append(f"{row.get('id')}: verifier startup failed for {variant}")
        usage = row.get("usage")
        if not isinstance(usage, dict):
            problems.append(f"{row.get('id')}: generation usage evidence is missing or malformed")
            continue
        if strict_temperature and not bench.llm_only.is_zero_temperature(usage.get("request_temperature")):
            problems.append(f"{row.get('id')}: usage lacks evidence of required numeric request temperature 0")
        for key in ("llm_response_id", "llm_request_id"):
            if key not in usage:
                problems.append(f"{row.get('id')}: usage lacks explicit {key}")
            elif usage[key] is not None and not isinstance(usage[key], str):
                problems.append(f"{row.get('id')}: usage {key} is neither null nor a string")
    return sorted(set(problems))


def write_process_log(path: Path, payload: bytes) -> dict | None:
    if not payload:
        return None
    write_bytes_once(path, payload)
    return pin_file(path)


def run_generated_bench(worktree: Path, prompt_round: int, mumei_bin: str, jobs: int, timeout: int) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env["LLM_BASE_URL"] = BASE_URL
    env["LLM_MODEL"] = MODEL
    command = [
        sys.executable, "scripts/run_contract_bench.py",
        "--arm", "llm-contract", "--runs", "1", "--contract-prompt-round", str(prompt_round), "--strict-temperature",
        "--jobs", str(jobs), "--timeout", str(timeout), "--mumei-bin", mumei_bin,
    ]
    return subprocess.run(command, cwd=worktree, env=env, capture_output=True, check=False)


def run_arm(worktree: Path, output_dir: Path, round_no: int, attempt: int, arm: str,
            mumei_bin: str, jobs: int, timeout: int, expected_case_ids: list[str]) -> dict:
    evidence_dir = output_dir / "rounds" / f"round{round_no:02d}" / f"attempt{attempt}" / f"arm{arm}"
    result = {
        "arm": arm,
        "prompt_round": ARM_PROMPTS[arm],
        "operational_failure": True,
        "error": None,
        "returncode": None,
        "artifact": None,
        "stdout": None,
        "stderr": None,
        "validation_problems": [],
    }
    try:
        completed = run_generated_bench(worktree, ARM_PROMPTS[arm], mumei_bin, jobs, timeout)
    except Exception as exc:
        result["error"] = type(exc).__name__
        return result
    result["returncode"] = completed.returncode
    try:
        produced = worktree / RESULT_RELATIVE_PATH
        if produced.is_file():
            target = evidence_dir / "artifact.json"
            evidence_dir.mkdir(parents=True, exist_ok=True)
            write_bytes_once(target, produced.read_bytes())
            pin = pin_file(target)
            pin["path"] = str(target.relative_to(output_dir))
            result["artifact"] = pin
            result["validation_problems"] = validate_artifact(target, arm, expected_case_ids, strict_temperature=True)
        else:
            result["validation_problems"] = ["artifact missing"]

        stdout_path = evidence_dir / "stdout.bin"
        stderr_path = evidence_dir / "stderr.bin"
        result["stdout"] = write_process_log(stdout_path, completed.stdout)
        result["stderr"] = write_process_log(stderr_path, completed.stderr)
        for key, path in (("stdout", stdout_path), ("stderr", stderr_path)):
            if result[key] is not None:
                result[key]["path"] = str(path.relative_to(output_dir))
    except Exception as exc:
        result["error"] = type(exc).__name__
        result["operational_failure"] = True
        return result
    result["operational_failure"] = bool(
        completed.returncode != 0 or result["artifact"] is None or result["validation_problems"]
    )
    return result


def add_worktree(commit: str, path: Path) -> None:
    subprocess.run(["git", "-C", str(REPO_ROOT), "worktree", "add", "--detach", str(path), commit],
                   capture_output=True, check=True)


def remove_worktree(path: Path) -> None:
    subprocess.run(["git", "-C", str(REPO_ROOT), "worktree", "remove", "--force", str(path)],
                   capture_output=True, check=False)


def run_round(commit: str, output_dir: Path, round_no: int, attempt: int,
              mumei_bin: str, jobs: int, timeout: int, expected_case_ids: list[str]) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"prompt-round3-r{round_no:02d}-") as tmp:
        root = Path(tmp)
        worktrees = {}
        try:
            for arm in ("A", "B"):
                path = root / f"arm{arm}"
                add_worktree(commit, path)
                worktrees[arm] = path
            with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
                futures = {
                    arm: pool.submit(run_arm, worktrees[arm], output_dir, round_no, attempt, arm,
                                     mumei_bin, jobs, timeout, expected_case_ids)
                    for arm in ("A", "B")
                }
                return {arm: futures[arm].result() for arm in ("A", "B")}
        except Exception as exc:
            failure = {"arm": None, "operational_failure": True, "error": type(exc).__name__,
                       "returncode": None, "artifact": None, "stdout": None, "stderr": None,
                       "validation_problems": ["round execution failed before complete arm evidence"]}
            return {"A": dict(failure), "B": dict(failure)}
        finally:
            for path in worktrees.values():
                remove_worktree(path)


def artifact_metrics(path: Path) -> dict:
    doc = load_strict_json(path)
    rows = doc["runs"][0]
    return {
        "raw_false_acceptance": sum(isinstance(row.get("buggy"), dict) and row["buggy"].get("outcome") == "proven" for row in rows),
        "both_right": sum(
            isinstance(row.get("buggy"), dict) and isinstance(row.get("fixed"), dict)
            and row["buggy"].get("outcome") == "refuted" and row["fixed"].get("outcome") == "proven"
            for row in rows
        ),
    }


def summarize_rounds(rounds: list[dict], output_dir: Path) -> dict:
    paired = []
    for entry in rounds:
        if entry["status"] != "measured":
            continue
        metrics = {}
        for arm in ("A", "B"):
            artifact = entry["attempts"][-1][arm]["artifact"]
            metrics[arm] = artifact_metrics(output_dir / artifact["path"])
        paired.append({"round": entry["round"], **metrics})
    return {
        "paired_rounds": len(paired),
        "rounds": paired,
        "armA_raw_false_acceptance": [row["A"]["raw_false_acceptance"] for row in paired],
        "armB_raw_false_acceptance": [row["B"]["raw_false_acceptance"] for row in paired],
        "armA_both_right": [row["A"]["both_right"] for row in paired],
        "armB_both_right": [row["B"]["both_right"] for row in paired],
    }


def execute(output_dir: Path, *, mumei_bin: str, jobs: int, timeout: int) -> int:
    if output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir())):
        raise FileExistsError(f"prompt-round3 output path is not an empty directory: {output_dir}")
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = output_dir / "manifest.json"
    config = source_configuration()
    verifier = verifier_configuration(mumei_bin)
    host = urllib.parse.urlsplit(BASE_URL).hostname or ""
    manifest = {
        "schema": SCHEMA,
        "started_at": utc_now(),
        "completed_at": None,
        "status": "running",
        "not_started_reason": None,
        "model": MODEL,
        "endpoint_host": host,
        "temperature": TEMPERATURE,
        "strict_generation_temperature": True,
        "llm_api_key_set": bool(os.environ.get("LLM_API_KEY")),
        "openai_api_key_set": bool(os.environ.get("OPENAI_API_KEY")),
        "configuration": config,
        "verifier": verifier,
        "expected_prompt_hashes": EXPECTED_PROMPT_HASHES,
        "preflight": None,
        "rounds": [],
        "metrics": None,
    }
    write_manifest(manifest_path, manifest)
    if config["mumei_demo_tracked_dirty"]:
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "tracked source checkout is dirty"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2
    if config["case_count"] != EXPECTED_CASE_COUNT:
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "contract corpus count differs from the pre-registration"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2
    verifier_path = Path(verifier.get("path") or "")
    if not verifier_path.is_file() or not os.access(verifier_path, os.X_OK):
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "mumei verifier binary is missing or not executable"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2
    if not str(verifier.get("version") or "").startswith("mumei "):
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "mumei verifier identity is unavailable"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2

    preflight_code, _ = preflight.capture(
        output_dir / "preflight", base_url=BASE_URL, model=MODEL, timeout=timeout,
    )
    metadata_path = output_dir / "preflight" / "metadata.json"
    preflight_evidence = {"exit_code": preflight_code, "metadata": pin_file(metadata_path)}
    body_path = output_dir / "preflight" / "response-body.bin"
    preflight_evidence["response_body"] = pin_file(body_path) if body_path.exists() else None
    try:
        recorded_meta = load_strict_json(metadata_path)
    except (OSError, UnicodeDecodeError, ValueError):
        recorded_meta = None
    preflight_evidence["ok"] = isinstance(recorded_meta, dict) and recorded_meta.get("ok") is True
    manifest["preflight"] = preflight_evidence
    write_manifest(manifest_path, manifest)
    if not isinstance(recorded_meta, dict):
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "provider preflight metadata is not parseable"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2
    if preflight_code != 0 or recorded_meta.get("status") != 200:
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "provider preflight did not return HTTP 200"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2
    if "temperature" in (recorded_meta.get("compatibility_dropped") or []):
        manifest["status"] = "not_started"
        manifest["not_started_reason"] = "provider preflight could not honor pinned temperature 0"
        manifest["completed_at"] = utc_now()
        write_manifest(manifest_path, manifest)
        return 2

    for round_no in range(1, ROUND_COUNT + 1):
        round_entry = {"round": round_no, "status": "not_measured", "attempts": []}
        for attempt in (1, 2):
            arm_results = run_round(
                config["mumei_demo_commit"], output_dir, round_no, attempt,
                mumei_bin, jobs, timeout, config["case_ids"],
            )
            arm_operational = {arm: bool(arm_results[arm]["operational_failure"]) for arm in ("A", "B")}
            operational = any(arm_operational.values())
            round_entry["attempts"].append({
                **arm_results,
                "operational_failure": operational,
                "arm_operational_failure": arm_operational,
            })
            if not operational:
                round_entry["status"] = "measured"
                break
        manifest["rounds"].append(round_entry)
        write_manifest(manifest_path, manifest)

    manifest["metrics"] = summarize_rounds(manifest["rounds"], output_dir)
    manifest["status"] = "completed"
    manifest["completed_at"] = utc_now()
    write_manifest(manifest_path, manifest)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="empty write-once evidence output directory")
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN") or shutil.which("mumei"),
                        help="mumei binary (default: $MUMEI_BIN, then mumei on PATH)")
    parser.add_argument("--jobs", type=int, default=4, help="cases run in parallel inside each arm")
    parser.add_argument("--timeout", type=int, default=120, help="per-verification and preflight timeout in seconds")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.mumei_bin:
        raise SystemExit("mumei binary not found; pass --mumei-bin or set MUMEI_BIN")
    return execute(args.output_dir, mumei_bin=args.mumei_bin, jobs=args.jobs, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
