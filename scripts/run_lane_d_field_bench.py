#!/usr/bin/env python3
"""Measure Lane D's frozen historical bug-fix pairs (deterministic or opt-in LLM arm)."""
from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

if __package__:
    from .capture_openrouter_preflight import capture as capture_preflight
    from .mumei_verify import classify
else:
    from capture_openrouter_preflight import capture as capture_preflight
    from mumei_verify import classify

ROOT = Path(__file__).resolve().parents[1]
VARIANTS = ("buggy", "fixed")
STAGES = ("audit", "extract_spec", "mumei_verify_automatic", "mumei_verify_manual")
DEFAULT_COMMAND_TIMEOUT = 60
DEFAULT_LLM_BASE_URL = "https://openrouter.ai/api/v1"
DEFAULT_LLM_MODEL = "openai/gpt-6-luna"
DEFAULT_LLM_TEMPERATURE = 0.0
DEFAULT_LLM_TIMEOUT = 180


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", type=Path, default=None, required=True,
                        help="Path to the built Mumei binary")
    parser.add_argument("--mumei-agent-bin", type=Path, default=None, required=True,
                        help="Path to the installed mumei-agent entry point")
    parser.add_argument("--output", type=Path, default=None, required=True,
                        help="Path for the raw JSON measurement")
    parser.add_argument("--enable-llm-arm", action="store_true",
                        help="Enable the opt-in LLM arm (runs a 1-completion preflight and checks llm_usage.calls > 0)")
    parser.add_argument("--llm-model", default=None,
                        help="Provider-prefixed model name for --enable-llm-arm (default: LLM_MODEL or openai/gpt-6-luna)")
    parser.add_argument("--llm-base-url", default=None,
                        help="OpenAI-compatible base URL for --enable-llm-arm (default: LLM_BASE_URL or https://openrouter.ai/api/v1)")
    parser.add_argument("--llm-temperature", type=float, default=None,
                        help="Sampling temperature for --enable-llm-arm (default: 0.0)")
    parser.add_argument("--llm-timeout", type=int, default=None,
                        help="Per-command timeout in seconds for --enable-llm-arm (default: 180)")
    parser.add_argument("--preflight-dir", type=Path, default=None,
                        help="Optional empty directory to save LLM preflight metadata.json and response-body.bin")
    return parser


def sanitize_base_url(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    host_part = f"[{host}]" if ":" in host else host
    netloc = f"{host_part}:{parsed.port}" if parsed.port is not None else host_part
    return urllib.parse.urlunsplit((parsed.scheme, netloc, parsed.path.rstrip("/"), "", ""))


def _is_loopback_host(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def resolve_llm_config(args: argparse.Namespace, parser: argparse.ArgumentParser) -> dict | None:
    llm_only = (args.llm_model, args.llm_base_url, args.llm_temperature,
                args.llm_timeout, args.preflight_dir)
    if not args.enable_llm_arm:
        if any(value is not None for value in llm_only):
            parser.error(
                "--llm-model, --llm-base-url, --llm-temperature, --llm-timeout, "
                "and --preflight-dir require --enable-llm-arm"
            )
        return None
    base_url = (args.llm_base_url or os.environ.get("LLM_BASE_URL") or DEFAULT_LLM_BASE_URL).strip()
    parsed_url = urllib.parse.urlsplit(base_url)
    if parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
        parser.error("invalid --llm-base-url: expected an http(s) URL with a hostname")
    if parsed_url.scheme == "http" and not _is_loopback_host(parsed_url.hostname):
        parser.error("--llm-base-url must use https for non-loopback hosts")
    model = (args.llm_model or os.environ.get("LLM_MODEL") or DEFAULT_LLM_MODEL).strip()
    if not model:
        parser.error("--llm-model must be non-empty")
    is_openrouter = (
        parsed_url.hostname == "openrouter.ai"
        or parsed_url.hostname.endswith(".openrouter.ai")
    )
    if is_openrouter:
        provider, sep, slug = model.partition("/")
        if not sep or not provider.strip() or not slug.strip():
            parser.error("OpenRouter --llm-model must include a provider prefix (e.g. openai/gpt-6-luna)")
    temperature = DEFAULT_LLM_TEMPERATURE if args.llm_temperature is None else args.llm_temperature
    if not math.isfinite(temperature) or temperature < 0:
        parser.error("--llm-temperature must be a finite number >= 0")
    timeout = DEFAULT_LLM_TIMEOUT if args.llm_timeout is None else args.llm_timeout
    if timeout <= 0:
        parser.error("--llm-timeout must be > 0")
    llm_key = os.environ.get("LLM_API_KEY") or ""
    openai_key = os.environ.get("OPENAI_API_KEY") or ""
    return {
        "api_key": llm_key,
        "llm_api_key_set": bool(llm_key),
        "openai_api_key_set": bool(openai_key),
        "base_url": base_url.rstrip("/"),
        "base_url_host": parsed_url.hostname,
        "base_url_sanitized": sanitize_base_url(base_url),
        "model": model,
        "temperature": temperature,
        "timeout": timeout,
    }


def run_preflight(llm_config: dict, preflight_dir: Path) -> tuple[bool, dict]:
    env = {"LLM_API_KEY": llm_config["api_key"]} if llm_config["api_key"] else {}
    code, meta = capture_preflight(
        preflight_dir,
        base_url=llm_config["base_url"],
        model=llm_config["model"],
        timeout=min(llm_config["timeout"], DEFAULT_COMMAND_TIMEOUT),
        temperature=llm_config["temperature"],
        environ=env,
    )
    dropped = meta.get("compatibility_dropped") if isinstance(meta.get("compatibility_dropped"), list) else []
    api_key = llm_config["api_key"]

    def _clean(value: object) -> object:
        return value.replace(api_key, "<redacted>") if isinstance(value, str) and api_key else value

    safe_error = _clean(meta.get("error"))
    failure_reason = None
    if code != 0 or meta.get("ok") is not True or meta.get("status") != 200:
        failure_reason = safe_error or f"preflight HTTP {meta.get('status')}"
    elif "temperature" in dropped:
        failure_reason = f"provider dropped pinned temperature {llm_config['temperature']} during preflight"
    summary = {
        "exit_code": code,
        "status": meta.get("status"),
        "ok": failure_reason is None,
        "captured_at": _clean(meta.get("captured_at")),
        "base_url_host": _clean(meta.get("base_url_host")),
        "model": _clean(meta.get("model")),
        "llm_response_id": _clean(meta.get("llm_response_id")),
        "llm_request_id": _clean(meta.get("llm_request_id")),
        "response_body_sha256": _clean(meta.get("response_body_sha256")),
        "response_body_bytes": meta.get("response_body_bytes"),
        "compatibility_dropped": [_clean(item) for item in dropped],
        "error": safe_error,
        "failure_reason": _clean(failure_reason),
    }
    return failure_reason is None, summary


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def revision(path: Path, *, excluded_root: Path | None = None) -> str | None:
    proc = subprocess.run(["git", "-C", str(path), "rev-parse", "--show-toplevel", "HEAD"],
                          capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        return None
    top_level, head = proc.stdout.splitlines()
    if excluded_root is not None and Path(top_level).resolve() == excluded_root.resolve():
        return None
    return head


def child_environment(work: Path, mumei_bin: Path, *,
                      llm_config: dict | None = None) -> dict[str, str]:
    loader_paths = {
        name: os.environ[name] for name in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH")
        if name in os.environ
    }
    env = {
        **loader_paths,
        "PATH": os.defpath,
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "TZ": "UTC",
        "HOME": str(work),
        "PYTHONHASHSEED": "0",
        "PYTHON_DOTENV_DISABLED": "1",
        "LLM_API_KEY": "",
        "OPENAI_API_KEY": "",
        "MUMEI_BIN": str(mumei_bin),
    }
    if llm_config is not None:
        env.update({
            "LLM_API_KEY": llm_config["api_key"],
            "OPENAI_API_KEY": "",
            "LLM_BASE_URL": llm_config["base_url"],
            "LLM_MODEL": llm_config["model"],
            "LLM_TEMPERATURE": str(llm_config["temperature"]),
            "MUMEI_SPEC_CACHE_DIR": "",
        })
    return env


def _redact_text(text: str, workspace: Path, redactions: tuple[str, ...]) -> str:
    cleaned = text.replace(str(workspace), "<workspace>")
    for secret in redactions:
        if secret:
            cleaned = cleaned.replace(secret, "<redacted>")
    return cleaned


def run_command(command: list[str], cwd: Path, env: dict, workspace: Path, *,
                timeout: int = DEFAULT_COMMAND_TIMEOUT,
                redactions: tuple[str, ...] = ()) -> dict:
    started = time.monotonic()
    stdout = stderr = ""
    status, exit_code = "exited", None
    try:
        proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, check=False)
        stdout, stderr, exit_code = proc.stdout, proc.stderr, proc.returncode
    except subprocess.TimeoutExpired as error:
        status = "timeout"
        stdout = (error.stdout or b"").decode("utf-8", errors="replace")
        stderr = (error.stderr or b"").decode("utf-8", errors="replace")
    except OSError as error:
        status = "startup_failed"
        stderr = f"{type(error).__name__}: {error.strerror}"
    elapsed = round(time.monotonic() - started, 6)
    return {
        "process_status": status,
        "exit_code": exit_code,
        "seconds": elapsed,
        "stdout": _redact_text(stdout, workspace, redactions),
        "stderr": _redact_text(stderr, workspace, redactions),
    }


def json_object(text: str) -> dict | None:
    try:
        result = json.loads(text)
    except json.JSONDecodeError:
        return None
    return result if isinstance(result, dict) else None


def parse_llm_usage(value: object) -> dict[str, int] | None:
    if not isinstance(value, dict):
        return None
    parsed: dict[str, int] = {}
    for key in ("calls", "prompt_tokens", "completion_tokens", "total_tokens"):
        raw = value.get(key)
        if isinstance(raw, bool) or not isinstance(raw, int) or raw < 0:
            return None
        parsed[key] = raw
    return parsed


def score_audit(case: dict, audit: dict, filename: str, *,
                require_llm_calls: bool = False) -> dict:
    report = json_object(audit["stdout"])
    findings = report.get("findings") if report is not None else None
    if (audit["process_status"] != "exited" or audit["exit_code"] not in (0, 1, 2)
            or not isinstance(findings, list)
            or not all(isinstance(row, dict) for row in findings)
            or not isinstance(report.get("spec_extracted"), bool)):
        result = {"status": "unscorable", "finding_count": None,
                  "matching_defect_findings": None, "other_verified_code_findings": None,
                  "spec_extracted": None, "target_clauses": None}
        if require_llm_calls:
            result.update({
                "llm_usage": None,
                "silent_fallback_detected": False,
                "llm_usage_error": "audit_unscorable",
            })
        return result
    code_findings = [
        row for row in findings if row.get("category") == "code"
        and row.get("evidence_tier") == "verified_defect_evidence"
    ]
    target = re.compile(rf"\b{re.escape(case['target_function'])}\b", re.IGNORECASE)
    mechanism = re.compile(case["defect_message_pattern"], re.IGNORECASE)
    matching = [
        row for row in code_findings
        if Path(str(row.get("source_file", ""))).name == filename
        and target.search(str(row.get("message", "")))
        and mechanism.search(str(row.get("message", "")))
    ]
    provenance = (report.get("spec_provenance") or {}).get(case["target_function"])
    scored = {
        "status": "scored" if matching or (audit["exit_code"] != 2 and report["spec_extracted"]) else "unscorable",
        "finding_count": len(findings),
        "matching_defect_findings": len(matching),
        "other_verified_code_findings": len(code_findings) - len(matching),
        "spec_extracted": report["spec_extracted"],
        "extraction_status": report.get("extraction_status"),
        "verification_status": report.get("verification_status"),
        "errors": report.get("errors", []),
        "target_clauses": provenance,
    }
    if require_llm_calls:
        usage = parse_llm_usage(report.get("llm_usage"))
        has_calls = usage is not None and usage["calls"] > 0
        if not has_calls:
            scored.update({
                "status": "unscorable",
                "finding_count": None,
                "matching_defect_findings": None,
                "other_verified_code_findings": None,
                "spec_extracted": None,
                "target_clauses": None,
                "llm_usage": usage,
                "silent_fallback_detected": True,
                "llm_usage_error": "no_llm_calls_recorded",
            })
        else:
            scored.update({
                "llm_usage": usage,
                "silent_fallback_detected": False,
                "llm_usage_error": None,
            })
    return scored


def _clause_count(value: object) -> int | None:
    if value is None:
        return 0
    if isinstance(value, str):
        return 1 if value.strip() else 0
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return len(value)
    return None


def score_extraction(process: dict, text: str) -> dict:
    spec = json_object(text)
    atoms = spec.get("atoms") if spec is not None else None
    if process["process_status"] != "exited" or process["exit_code"] != 0:
        reason = (process["stderr"].strip().splitlines() or [
            f"exit {process['exit_code']}" if process["process_status"] == "exited"
            else process["process_status"]
        ])[-1]
    elif not isinstance(atoms, list) or not all(
        isinstance(atom, dict)
        and all(_clause_count(atom.get(key)) is not None for key in ("requires", "ensures"))
        for atom in atoms
    ):
        reason = "missing or invalid forge atoms"
    elif not atoms:
        reason = "no forge atoms"
    else:
        return {
            "status": "extracted",
            "counts": {"atoms": len(atoms), **{
                key: sum(_clause_count(atom.get(key)) or 0 for atom in atoms)
                for key in ("requires", "ensures")
            }},
            "forge_spec": spec,
        }
    return {"status": "extraction_failed", "reason": reason, "counts": None}


def verify_modules(modules: list[Path], cwd: Path, env: dict,
                   workspace: Path, mumei_bin: Path, unavailable: str) -> dict:
    checked = []
    for index, path in enumerate(modules):
        run_dir = cwd / f"verify-{index}"
        run_dir.mkdir()
        source = path.read_text(encoding="utf-8")
        (run_dir / "module.mm").write_text(source, encoding="utf-8")
        proc = run_command([str(mumei_bin), "verify", "module.mm", "--json"],
                           run_dir, env, workspace)
        report = json_object(proc["stdout"])
        result = classify(report, proc["exit_code"])
        if result["outcome"] == "proven" and not (
            report.get("verified") or (report.get("atom") and report.get("outcome_class") == "passed")
        ):
            result = {"outcome": "inconclusive", "status": "no_items_verified"}
        checked.append({"name": path.name, "source": source, "result": result, **proc})
    return {
        "status": "attempted" if checked else unavailable,
        "seconds": round(sum(row["seconds"] for row in checked), 6) if checked else None,
        "modules": checked,
    }


def run_variant(case: dict, variant: str, corpus: Path, workspace: Path,
                agent_bin: Path, mumei_bin: Path, *,
                llm_config: dict | None = None) -> dict:
    work = workspace / f"{case['case_id']}-{variant}"
    work.mkdir()
    det_env = child_environment(work, mumei_bin)
    agent_env = child_environment(work, mumei_bin, llm_config=llm_config) if llm_config else det_env
    timeout = llm_config["timeout"] if llm_config else DEFAULT_COMMAND_TIMEOUT
    redactions = (llm_config["api_key"],) if llm_config and llm_config["api_key"] else ()
    src = corpus / case[f"{variant}_file"]
    shutil.copyfile(src, work / src.name)
    audit = run_command([str(agent_bin), "audit", "--code-file", src.name, "--language",
                         case["language"], "--json"], work, agent_env, workspace,
                        timeout=timeout, redactions=redactions)
    extract = run_command([str(agent_bin), "extract-spec", "--code-file", src.name,
                            "--code-language", case["language"], "--output", "spec.json"],
                           work, agent_env, workspace,
                           timeout=timeout, redactions=redactions)
    spec_path = work / "spec.json"
    spec_text = spec_path.read_text(encoding="utf-8", errors="replace") if spec_path.is_file() else ""
    if redactions:
        spec_text = _redact_text(spec_text, workspace, redactions)
    extract.update(score_extraction(extract, spec_text))
    audit.update(score_audit(case, audit, src.name, require_llm_calls=llm_config is not None))
    automatic = verify_modules(
        sorted(work.glob("*.mm")), work, det_env, workspace, mumei_bin,
        "extraction_failed" if extract["status"] == "extraction_failed" else "not_produced",
    )
    manual_path = case.get("human_contracts", {}).get(variant)
    # Use a distinct verification directory even if an automatic module was emitted.
    manual_dir = work / "manual"
    manual_dir.mkdir()
    manual = verify_modules([corpus / manual_path] if manual_path else [], manual_dir,
                            det_env, workspace, mumei_bin, "out_of_profile")
    return {
        "input_sha256": digest(src),
        "audit": audit,
        "extract_spec": extract,
        "mumei_verify_automatic": automatic,
        "mumei_verify_manual": manual,
    }


def summarize(rows: list[dict]) -> dict:
    detection, human = {}, {}
    audit_extracted = extraction_successes = outside = 0
    clause_counts = dict.fromkeys(("atoms", "requires", "ensures"), 0)
    audit_clauses = dict.fromkeys(("requires", "ensures"), 0)
    audit_nonplaceholder = audit_clauses.copy()
    failures = {}
    by_stage = {stage: [] for stage in STAGES}
    for row in rows:
        case_id = row["case_id"]
        buggy, fixed = (row["variants"][variant] for variant in VARIANTS)
        detection[case_id] = {
            "buggy_audit_status": buggy["audit"]["status"],
            "detected": bool(buggy["audit"]["matching_defect_findings"]),
            "fixed_audit_status": fixed["audit"]["status"],
            "fixed_false_alarms": fixed["audit"]["matching_defect_findings"]
            if fixed["audit"]["status"] == "scored" else None,
            "other_fixed_verified_code_findings": fixed["audit"]["other_verified_code_findings"],
        }
        outside += row["profile_expectation"] == "out_of_profile"
        for result in (buggy, fixed):
            audit_extracted += result["audit"]["spec_extracted"] is True
            target_clauses = result["audit"]["target_clauses"] or {}
            for key in audit_clauses:
                entries = target_clauses.get(key, [])
                audit_clauses[key] += len(entries)
                audit_nonplaceholder[key] += sum(
                    str(entry.get("clause", "")).strip().lower() not in ("", "true")
                    for entry in entries
                )
            extract = result["extract_spec"]
            for stage in STAGES:
                if result[stage]["seconds"] is not None:
                    by_stage[stage].append(result[stage]["seconds"])
            if extract["status"] == "extracted":
                extraction_successes += 1
                for key in clause_counts:
                    clause_counts[key] += extract["counts"][key]
            else:
                reason = extract["reason"]
                failures[reason] = failures.get(reason, 0) + 1
        fixed_modules = fixed["mumei_verify_manual"]["modules"]
        human[case_id] = {
            "status": fixed_modules[0]["result"]["outcome"] if fixed_modules else "not_measured_out_of_profile",
            "authored_clauses": ({
                key: len(re.findall(rf"^\s*{key}:", fixed_modules[0]["source"], re.MULTILINE))
                for key in ("requires", "ensures", "invariant")
            } if fixed_modules else None),
            "reused_automatic_clauses": 0 if fixed_modules else None,
            "auto_audit_target_clauses": fixed["audit"]["target_clauses"],
            "notes": row["expected_human_contract_notes"],
        }
    return {
        "real_bug_detection": {
            "detected": sum(case["detected"] for case in detection.values()),
            "total": len(rows),
            "buggy_unscorable_cases": sum(case["buggy_audit_status"] == "unscorable" for case in detection.values()),
            "fixed_unscorable_cases": sum(case["fixed_audit_status"] == "unscorable" for case in detection.values()),
            "fixed_cases_with_false_alarms": sum((case["fixed_false_alarms"] or 0) > 0 for case in detection.values()),
            "fixed_false_alarm_findings": sum(case["fixed_false_alarms"] or 0 for case in detection.values()),
            "per_case": detection,
        },
        "automatic_spec_generation": {
            "extract_spec_extracted_variants": extraction_successes,
            "total_variants": 2 * len(rows),
            "extracted_clause_counts": clause_counts,
            "extraction_failed_variants": sum(failures.values()),
            "failure_reasons": failures,
            "audit_spec_extracted_variants": audit_extracted,
            "audit_target_clause_counts": audit_clauses,
            "audit_target_nonplaceholder_clause_counts": audit_nonplaceholder,
            "out_of_profile_cases": outside,
        },
        "human_editing_required": human,
        "verification_time_seconds": {
            "total": round(sum(sum(values) for values in by_stage.values()), 6),
            "by_stage": {key: {"attempted_variants": len(values),
                               "seconds": round(sum(values), 6) if values else None}
                         for key, values in by_stage.items()},
        },
    }


def summarize_llm_arm(rows: list[dict], llm_config: dict, preflight_meta: dict) -> dict:
    audit_with_calls = silent_fallbacks = audit_unscorable = extract_failed = outside = 0
    totals = dict.fromkeys(("calls", "prompt_tokens", "completion_tokens", "total_tokens"), 0)
    audit_seconds: list[float] = []
    extract_seconds: list[float] = []
    extract_failure_reasons: dict[str, int] = {}
    for row in rows:
        outside += row["profile_expectation"] == "out_of_profile"
        for variant in VARIANTS:
            result = row["variants"][variant]
            audit = result["audit"]
            extract = result["extract_spec"]
            if audit.get("seconds") is not None:
                audit_seconds.append(audit["seconds"])
            if extract.get("seconds") is not None:
                extract_seconds.append(extract["seconds"])
            if audit.get("status") == "unscorable":
                audit_unscorable += 1
            if audit.get("silent_fallback_detected") is True:
                silent_fallbacks += 1
            usage = parse_llm_usage(audit.get("llm_usage"))
            if usage is not None and usage["calls"] > 0:
                audit_with_calls += 1
                for key in totals:
                    totals[key] += usage[key]
            if extract.get("status") != "extracted":
                extract_failed += 1
                reason = str(extract.get("reason") or "unknown")
                extract_failure_reasons[reason] = extract_failure_reasons.get(reason, 0) + 1
    total_variants = 2 * len(rows)
    if silent_fallbacks > 0:
        status = "measured_with_silent_fallback"
    elif audit_unscorable > 0 or audit_with_calls < total_variants:
        status = "measured_with_unscorable_audits"
    else:
        status = "measured"
    audit_time = round(sum(audit_seconds), 6) if audit_seconds else None
    extract_time = round(sum(extract_seconds), 6) if extract_seconds else None
    total_llm_time = round((audit_time or 0.0) + (extract_time or 0.0), 6) if (audit_seconds or extract_seconds) else None
    return {
        "status": status,
        "model": llm_config["model"],
        "base_url_host": llm_config["base_url_host"],
        "base_url_sanitized": llm_config["base_url_sanitized"],
        "temperature": llm_config["temperature"],
        "timeout_seconds": llm_config["timeout"],
        "cache_disabled": True,
        "llm_api_key_set": llm_config["llm_api_key_set"],
        "openai_api_key_set": llm_config["openai_api_key_set"],
        "preflight": preflight_meta,
        "llm_usage_summary": {
            "audit_variants_with_llm_calls": audit_with_calls,
            "audit_variants_total": total_variants,
            "silent_fallback_variants": silent_fallbacks,
            "total_calls": totals["calls"],
            "total_prompt_tokens": totals["prompt_tokens"],
            "total_completion_tokens": totals["completion_tokens"],
            "total_tokens": totals["total_tokens"],
            "cost_usd": None,
            "cost_note": "mumei-agent records token counts only; pricing depends on provider rates",
        },
        "model_time_seconds": {
            "audit": audit_time,
            "extract_spec": extract_time,
            "total_llm_stages": total_llm_time,
        },
        "failures_and_out_of_profile": {
            "audit_unscorable_variants": audit_unscorable,
            "silent_fallback_variants": silent_fallbacks,
            "extract_spec_failed_variants": extract_failed,
            "extract_spec_failure_reasons": extract_failure_reasons,
            "out_of_profile_cases": outside,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    llm_config = resolve_llm_config(args, parser)
    mumei_bin, agent_bin = args.mumei_bin.absolute(), args.mumei_agent_bin.absolute()
    for binary in (mumei_bin, agent_bin):
        if not binary.is_file() or not os.access(binary, os.X_OK):
            parser.error(f"not an executable file: {binary}")
    corpus = ROOT / "lane_d"
    manifest = corpus / "manifest.json"
    metadata = {
        "demo_head": revision(ROOT),
        "mumei_head": revision(mumei_bin.parent, excluded_root=ROOT),
        "mumei_agent_head": revision(agent_bin.parent, excluded_root=ROOT),
        "mumei_binary_sha256": digest(mumei_bin),
        "mumei_agent_entrypoint_sha256": digest(agent_bin),
        "runner_sha256": digest(Path(__file__)),
        "corpus_manifest_sha256": digest(manifest),
        "python_version": platform.python_version(),
        "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    exit_code = 0
    with tempfile.TemporaryDirectory(prefix="lane-d-") as temporary:
        workspace = Path(temporary)
        if llm_config is not None:
            preflight_dir = args.preflight_dir.absolute() if args.preflight_dir else (workspace / "preflight")
            try:
                preflight_ok, preflight_meta = run_preflight(llm_config, preflight_dir)
            except FileExistsError as error:
                parser.error(str(error))
            if not preflight_ok:
                result = {
                    "schema": "mumei-demo.lane-d-results/v1",
                    "toolchain": metadata,
                    "llm_arm": {
                        "status": "preflight_failed",
                        "model": llm_config["model"],
                        "base_url_host": llm_config["base_url_host"],
                        "base_url_sanitized": llm_config["base_url_sanitized"],
                        "temperature": llm_config["temperature"],
                        "timeout_seconds": llm_config["timeout"],
                        "cache_disabled": True,
                        "llm_api_key_set": llm_config["llm_api_key_set"],
                        "openai_api_key_set": llm_config["openai_api_key_set"],
                        "preflight": preflight_meta,
                    },
                    "metrics": summarize([]),
                    "cases": [],
                }
                args.output.parent.mkdir(parents=True, exist_ok=True)
                args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                print(
                    f"Lane D LLM preflight failed ({preflight_meta['failure_reason']}); wrote {args.output}",
                    file=sys.stderr,
                )
                return 2
        rows = [
            {**case, "variants": {
                variant: run_variant(case, variant, corpus, workspace, agent_bin, mumei_bin,
                                     llm_config=llm_config)
                for variant in VARIANTS
            }}
            for case in json.loads(manifest.read_text(encoding="utf-8"))["cases"]
        ]
    if llm_config is not None:
        llm_arm = summarize_llm_arm(rows, llm_config, preflight_meta)
        if llm_arm["status"] != "measured":
            exit_code = 1
    else:
        llm_arm = {
            "status": "not_measured",
            "reason": "No LLM credentials configured for deterministic Lane D run",
        }
    result = {
        "schema": "mumei-demo.lane-d-results/v1",
        "toolchain": metadata,
        "llm_arm": llm_arm,
        "metrics": summarize(rows),
        "cases": rows,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote Lane D results: {args.output}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
