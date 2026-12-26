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
from collections.abc import Callable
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
    parser.add_argument("--llm-generate", action="store_true", default=None,
                        help="Generate and verify new .mm implementations; requires --enable-llm-arm")
    parser.add_argument("--anchor-signature", action="store_true",
                        help="Require in-profile projection signatures; requires --llm-generate")
    parser.add_argument("--intent-origin", action="store_true",
                        help="Generate contracts from pre-fix documentation and transplant them onto both projections")
    parser.add_argument("--mumei-repo", type=Path, default=None,
                        help="Mumei checkout passed to extract-spec; requires --llm-generate")
    parser.add_argument("--auto-mm-dir", type=Path, default=None,
                        help="Empty directory for generated and transplanted .mm evidence; requires --llm-generate")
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
    if args.intent_origin and not args.enable_llm_arm:
        parser.error("--intent-origin requires --enable-llm-arm")
    if args.intent_origin and not args.llm_generate:
        parser.error("--intent-origin requires --llm-generate")
    if args.intent_origin and not args.anchor_signature:
        parser.error("--intent-origin requires --anchor-signature")
    if args.llm_generate and not args.enable_llm_arm:
        parser.error("--llm-generate requires --enable-llm-arm")
    if args.anchor_signature and not args.llm_generate:
        parser.error("--anchor-signature requires --llm-generate")
    if not args.llm_generate and (args.mumei_repo is not None or args.auto_mm_dir is not None):
        parser.error("--mumei-repo and --auto-mm-dir require --llm-generate")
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
                redactions: tuple[str, ...] = (),
                preexec_fn: Callable[[], None] | None = None) -> dict:
    started = time.monotonic()
    stdout = stderr = ""
    status, exit_code = "exited", None
    try:
        proc = subprocess.run(command, cwd=cwd, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace",
                              timeout=timeout, check=False, preexec_fn=preexec_fn)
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
                   workspace: Path, mumei_bin: Path, unavailable: str, *,
                   report_parse_errors: bool = False, redactions: tuple[str, ...] = ()) -> dict:
    checked = []
    for index, path in enumerate(modules):
        run_dir = cwd / f"verify-{index}"
        run_dir.mkdir()
        source = path.read_text(encoding="utf-8")
        (run_dir / "module.mm").write_text(source, encoding="utf-8")
        command_options = {"redactions": redactions} if redactions else {}
        proc = run_command([str(mumei_bin), "verify", "module.mm", "--json"],
                           run_dir, env, workspace, **command_options)
        report = json_object(proc["stdout"])
        result = classify(report, proc["exit_code"])
        if result["outcome"] == "proven" and not (
            report.get("verified") or (report.get("atom") and report.get("outcome_class") == "passed")
        ):
            result = {"outcome": "inconclusive", "status": "no_items_verified"}
        if report_parse_errors and report is not None and (
            report.get("status") == "parse_error" or any(
                diag["message"].startswith("Syntax error(s) in ")
                or "__mumei_unexpected_token" in diag["message"]
                for diag in result.get("diagnostics", ())
            )
        ):
            result["outcome"] = "parse_error"
        if report_parse_errors:
            source = _redact_text(source, workspace, redactions)
        checked.append({"name": path.name, "source": source, "result": result, **proc})
    return {
        "status": "attempted" if checked else unavailable,
        "seconds": round(sum(row["seconds"] for row in checked), 6) if checked else None,
        "modules": checked,
    }


ATOM_HEADER = re.compile(r"\s*atom\s+(?P<name>[A-Za-z_]\w*)\s*\((?P<params>[^()]*)\)\s*->\s*(?P<return_type>[A-Za-z_]\w*)")
PARAMETER = re.compile(r"\s*([A-Za-z_]\w*)\s*:\s*([A-Za-z_]\w*)\s*")
ATOM_CLAUSE = re.compile(r"\s*(requires|ensures|effects|body)\s*:\s*")
SOURCE_LITERAL = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*')
CLAUSE_TOKENS = re.compile(r"[()\[\]{};]|\b(?:requires|ensures|effects|body)\s*:")
DELIMITERS = {"(": ")", "[": "]", "{": "}"}


def projection_atoms(source: str) -> list[dict]:
    # Only accept plain atom modules in the projection grammar, not arbitrary Mumei items.
    masked = SOURCE_LITERAL.sub(
        lambda match: re.sub(r"[^\r\n]", " " if match[0].startswith("//") else "_", match[0]),
        source,
    )
    atoms = []
    cursor = 0
    while masked[cursor:].strip():
        header = ATOM_HEADER.match(masked, cursor)
        if header is None:
            raise ValueError("expected a plain atom header")
        params = []
        parameters = header["params"].strip().removesuffix(",").strip()
        if parameters or header["params"].strip():
            for chunk in parameters.split(","):
                parameter = PARAMETER.fullmatch(chunk)
                if parameter is None:
                    raise ValueError("unsupported atom parameter syntax")
                params.append(parameter.groups())
        if len({name for name, _ in params}) != len(params):
            raise ValueError("duplicate parameter name")
        cursor = header.end()
        clauses = {}
        while True:
            clause = ATOM_CLAUSE.match(masked, cursor)
            if clause is None:
                raise ValueError("expected a supported atom clause or body")
            name = clause[1]
            if name in clauses:
                raise ValueError(f"duplicate {name} clause")
            closers = []
            for token in CLAUSE_TOKENS.finditer(masked, clause.end()):
                char = token[0]
                if char == ";" and not closers:
                    break
                if char in DELIMITERS:
                    closers.append(DELIMITERS[char])
                elif char in (")", "]", "}") and (not closers or char != closers.pop()):
                    raise ValueError(f"unbalanced delimiters in {name} clause")
                elif char.endswith(":") and not closers:
                    raise ValueError(f"unterminated {name} clause")
                if name == "body" and char == "}" and not closers and masked[clause.end()] == "{":
                    suffix = masked[token.end():]
                    terminator = re.match(r"\s*;", suffix)
                    if terminator or not suffix.strip() or ATOM_HEADER.match(suffix):
                        cursor = token.end() + (terminator.end() if terminator else 0)
                        break
            else:
                raise ValueError(f"unterminated {name} clause")
            if token[0] == ";":
                if not masked[clause.end():token.start()].strip():
                    raise ValueError(f"empty {name} clause")
                cursor = token.end()
            start = clause.start(1)
            clauses[name] = (start, cursor)
            if name == "body":
                break
        atoms.append({
            "name": header["name"], "params": params, "return_type": header["return_type"], "clauses": clauses,
        })
    return atoms


def atom_signature(atom: dict) -> str:
    parameters = ", ".join(f"{name}: {kind}" for name, kind in atom["params"])
    return f"{atom['name']}({parameters}) -> {atom['return_type']}"


def shared_projection_signature(case: dict, corpus: Path) -> str:
    signatures = []
    for variant in VARIANTS:
        path = corpus / case["human_contracts"][variant]
        atoms = projection_atoms(path.read_text(encoding="utf-8"))
        if len(atoms) != 1:
            raise ValueError(f"{variant} projection must contain exactly one atom")
        signatures.append(atom_signature(atoms[0]))
    if signatures[0] != signatures[1]:
        raise ValueError("buggy and fixed projection signatures differ")
    return signatures[0]


def transplant_contracts(generated_source: str, target_mm_source: str) -> dict:
    def unavailable(reason: str) -> dict:
        return {"status": "not_transplantable", "reason": reason, "transplanted_source": None}

    try:
        generated = projection_atoms(generated_source)
        targets = projection_atoms(target_mm_source)
    except ValueError as error:
        return unavailable(str(error))
    if len(targets) != 1:
        return unavailable("expected exactly one target atom")
    if not generated:
        return unavailable("no generated atom")
    target = targets[0]
    for field, reason in (
        (lambda atom: len(atom["params"]), "parameter count mismatch"),
        (lambda atom: [name for name, _ in atom["params"]], "parameter name mismatch"),
        (lambda atom: [kind for _, kind in atom["params"]], "parameter type mismatch"),
        (lambda atom: atom["return_type"], "return type mismatch"),
    ):
        generated = [atom for atom in generated if field(atom) == field(target)]
        if not generated:
            return unavailable(reason)
    if len(generated) != 1:
        return unavailable("multiple generated atoms match the target signature")
    keys = ("requires", "ensures")
    clauses = generated[0]["clauses"]
    replacements = {key: generated_source[slice(*clauses[key])] for key in keys if key in clauses}
    if not replacements:
        return unavailable("generated atom has no requires or ensures")

    target_clauses = target["clauses"]
    edits = [(*target_clauses[key], replacements.pop(key, "")) for key in keys if key in target_clauses]
    if replacements:
        anchor = min(start for start, _ in target_clauses.values())
        line_start = target_mm_source.rfind("\n", 0, anchor) + 1
        indent = target_mm_source[line_start:anchor]
        separator = "\n" + indent if not indent.strip() else " "
        edits.append((anchor, anchor, separator.join(replacements.values()) + separator))
    for start, end, text in sorted(edits, reverse=True):
        target_mm_source = target_mm_source[:start] + text + target_mm_source[end:]
    return {"status": "transplanted", "reason": None, "transplanted_source": target_mm_source}


def restrict_to_projection_domain(transplanted_source: str, target_mm_source: str) -> dict:
    def unavailable(reason: str) -> dict:
        return {"status": "not_transplantable", "reason": reason, "transplanted_source": None}

    try:
        transplanted_atoms = projection_atoms(transplanted_source)
        target_atoms = projection_atoms(target_mm_source)
    except ValueError as error:
        return unavailable(str(error))
    if len(transplanted_atoms) != 1:
        return unavailable("expected exactly one transplanted atom")
    if len(target_atoms) != 1:
        return unavailable("expected exactly one target atom")
    transplanted, target = transplanted_atoms[0], target_atoms[0]
    if (
        transplanted["params"] != target["params"]
        or transplanted["return_type"] != target["return_type"]
    ):
        return unavailable("projection signatures differ")

    transplanted_requires = transplanted["clauses"].get("requires")
    target_requires = target["clauses"].get("requires")
    if target_requires is None:
        return {"status": "transplanted", "reason": None, "transplanted_source": transplanted_source}
    if transplanted_requires is None:
        target_clause = target_mm_source[slice(*target_requires)]
        anchor = min(start for start, _ in transplanted["clauses"].values())
        line_start = transplanted_source.rfind("\n", 0, anchor) + 1
        indent = transplanted_source[line_start:anchor]
        separator = "\n" + indent if not indent.strip() else " "
        source = transplanted_source[:anchor] + target_clause + separator + transplanted_source[anchor:]
        return {"status": "transplanted", "reason": None, "transplanted_source": source}

    def expression_clause(source: str, clause: tuple[int, int]) -> tuple[str, int, int] | None:
        start, end = clause
        match = re.fullmatch(r"requires\s*:\s*(?P<expression>.*?)\s*;\s*", source[start:end], re.DOTALL)
        if match is None:
            return None
        expression = match.group("expression").strip()
        if not expression:
            return None
        return expression, start + match.start("expression"), start + match.end("expression")

    generated_clause = expression_clause(transplanted_source, transplanted_requires)
    projection_clause = expression_clause(target_mm_source, target_requires)
    if generated_clause is None or projection_clause is None:
        return unavailable("could not parse requires clause")
    generated_expression, replace_start, replace_end = generated_clause
    projection_expression = projection_clause[0]
    source = (
        transplanted_source[:replace_start]
        + f"({generated_expression}) && ({projection_expression})"
        + transplanted_source[replace_end:]
    )
    return {"status": "transplanted", "reason": None, "transplanted_source": source}


def write_source(path: Path, source: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="") as stream:
        stream.write(source)


def run_variant(case: dict, variant: str, corpus: Path, workspace: Path,
                agent_bin: Path, mumei_bin: Path, *,
                llm_config: dict | None = None, llm_generate: bool = False,
                mumei_repo: Path | None = None, auto_mm_dir: Path | None = None,
                target_signature: str | None = None) -> dict:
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
    extract_command = [str(agent_bin), "extract-spec", "--code-file", src.name,
                       "--code-language", case["language"], "--output", "spec.json"]
    auto_path = Path("auto") / f"{variant}.mm"
    if llm_generate:
        (work / auto_path.parent).mkdir()
        extract_command.extend(("--generate", "--generate-output", auto_path.as_posix()))
        if mumei_repo is not None:
            extract_command.extend(("--mumei-repo", str(mumei_repo.absolute())))
        if target_signature is not None:
            extract_command.extend(("--target-signature", target_signature))
    extract = run_command(extract_command, work, agent_env, workspace,
                          timeout=timeout, redactions=redactions)
    spec_path = work / "spec.json"
    spec_text = spec_path.read_text(encoding="utf-8", errors="replace") if spec_path.is_file() else ""
    if redactions:
        spec_text = _redact_text(spec_text, workspace, redactions)
    extract_score = score_extraction(extract, spec_text)
    if llm_generate and spec_text:
        # In generate mode the CLI writes the spec before reporting generation failure.
        written_spec_score = score_extraction({"process_status": "exited", "exit_code": 0}, spec_text)
        if written_spec_score["status"] == "extracted":
            extract_score = written_spec_score
    extract.update(extract_score)
    audit.update(score_audit(case, audit, src.name, require_llm_calls=llm_config is not None))
    generated_paths = sorted(
        path for path in (work / auto_path.parent).glob("*.mm")
        if path.is_file() and path.stat().st_size > 0
    ) if llm_generate else []
    automatic = verify_modules(
        generated_paths + sorted(work.glob("*.mm")), work, det_env, workspace, mumei_bin,
        "extraction_failed" if extract["status"] == "extraction_failed" else "not_produced",
        report_parse_errors=llm_generate, redactions=redactions if llm_generate else (),
    )
    manual_path = case.get("human_contracts", {}).get(variant)
    # Use a distinct verification directory even if an automatic module was emitted.
    manual_dir = work / "manual"
    manual_dir.mkdir()
    manual = verify_modules([corpus / manual_path] if manual_path else [], manual_dir,
                            det_env, workspace, mumei_bin, "out_of_profile")
    result = {
        "input_sha256": digest(src),
        "audit": audit,
        "extract_spec": extract,
        "mumei_verify_automatic": automatic,
        "mumei_verify_manual": manual,
    }
    if llm_generate:
        generated = next(
            (module for path, module in zip(generated_paths, automatic["modules"]) if path == work / auto_path),
            None,
        )
        source = generated["source"] if generated else None
        if source is not None and auto_mm_dir is not None:
            write_source(auto_mm_dir / "generated" / case["case_id"] / auto_path.name, source)
        failure_reason = None
        if extract["process_status"] != "exited" or extract["exit_code"] != 0:
            fallback = (
                "no_mm_produced" if generated is None else f"extract-spec exited {extract['exit_code']}"
            ) if extract["process_status"] == "exited" else extract["process_status"]
            failure_reason = (extract["stderr"].strip().splitlines() or [fallback])[-1][:300]
        elif generated is None:
            failure_reason = "no_mm_produced"
        result["auto_mm"] = {
            "generated": generated is not None,
            "output_path": auto_path.as_posix(),
            "source": source,
            "source_sha256": hashlib.sha256(source.encode("utf-8")).hexdigest() if source is not None else None,
            "extract_exit_code": extract["exit_code"],
            "failure_reason": failure_reason,
            "verify_outcome": generated["result"]["outcome"] if generated else None,
            "verify_seconds": generated["seconds"] if generated else None,
        }
    return result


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


def measure_discrimination(rows: list[dict], corpus: Path, workspace: Path, mumei_bin: Path,
                           auto_mm_dir: Path | None) -> dict:
    measurements = {}
    for row in rows:
        contracts = row.get("human_contracts", {})
        if row["profile_expectation"] != "in_profile" or not all(contracts.get(v) for v in VARIANTS):
            continue
        case_id = row["case_id"]
        targets = {variant: (corpus / contracts[variant]).read_text(encoding="utf-8") for variant in VARIANTS}
        measurements[case_id] = {}
        for origin in VARIANTS:
            auto_mm = row["variants"][origin]["auto_mm"]
            source = auto_mm["source"]
            if source is None or auto_mm["verify_outcome"] == "parse_error":
                reason = "no generated .mm" if source is None else "generated .mm has a parse error"
                measurements[case_id][origin] = {
                    "status": "not_transplantable",
                    "reason": reason,
                    "discriminates": None,
                    "domain_restricted": _domain_restricted_failure(reason),
                }
                continue
            paired = {variant: transplant_contracts(source, target) for variant, target in targets.items()}
            mismatches = [
                f"{variant}: {result['reason']}"
                for variant, result in paired.items() if result["status"] == "not_transplantable"
            ]
            if mismatches:
                reason = "; ".join(mismatches)
                measurements[case_id][origin] = {
                    "status": "not_transplantable", "reason": reason, "discriminates": None,
                    "domain_restricted": _domain_restricted_failure(reason),
                }
                continue
            verified = {}
            for variant, result in paired.items():
                filename = f"from_{origin}_onto_{variant}.mm"
                work = workspace / "transplanted" / case_id / Path(filename).stem
                module_path = work / filename
                transplanted_source = result["transplanted_source"]
                write_source(module_path, transplanted_source)
                if auto_mm_dir is not None:
                    write_source(auto_mm_dir / "transplanted" / case_id / filename, transplanted_source)
                verified[variant] = verify_modules(
                    [module_path], work, child_environment(work, mumei_bin),
                    workspace, mumei_bin, "not_produced", report_parse_errors=True,
                )["modules"][0]
            measurements[case_id][origin] = {
                "status": "transplanted",
                "reason": None,
                "discriminates": (
                    verified["buggy"]["result"]["outcome"] == "refuted"
                    and verified["fixed"]["result"]["outcome"] == "proven"
                ),
                "targets": verified,
                "domain_restricted": _verify_domain_restricted_pair(
                    paired, targets, case_id, origin, workspace, mumei_bin, auto_mm_dir,
                ),
            }
    return measurements


def summarize_domain_restricted_origins(discrimination: dict) -> dict:
    classifications = ("discriminates", "vacuous_or_weak", "overstrict", "inconclusive")
    counts = {classification: 0 for classification in classifications}
    discriminating_origins = []
    for case_id, origins in discrimination.items():
        for origin in VARIANTS:
            restricted = origins.get(origin, {}).get("domain_restricted")
            if restricted is None:
                continue
            classification = restricted["classification"]
            counts[classification] += 1
            if classification == "discriminates":
                discriminating_origins.append({"case_id": case_id, "origin": origin})
    return {
        "classification_counts_domain_restricted": counts,
        "discriminating_count_domain_restricted": len(discriminating_origins),
        "discriminating_case_origin_ids_domain_restricted": discriminating_origins,
    }


def summarize_auto_mm(rows: list[dict], discrimination: dict) -> dict:
    results = [result for row in rows for result in row["variants"].values()]
    generated = 0
    outcomes = dict.fromkeys(("proven", "refuted", "inconclusive", "parse_error", "other"), 0)
    failures: dict[str, int] = {}
    verify_seconds = []
    for result in results:
        auto = result["auto_mm"]
        if auto["generated"]:
            generated += 1
            outcome = auto["verify_outcome"]
            outcomes[outcome if outcome in outcomes else "other"] += 1
            verify_seconds.append(auto["verify_seconds"])
        reason = auto["failure_reason"]
        if reason is not None:
            failures[reason] = failures.get(reason, 0) + 1
    return {
        "enabled": True,
        "generated_variants": generated,
        "total_variants": len(results),
        "generation_rate": generated / len(results) if results else None,
        "verify_outcomes": outcomes,
        "verify_seconds": round(sum(verify_seconds), 6) if verify_seconds else None,
        "extract_generate_seconds": round(sum(result["extract_spec"]["seconds"] for result in results), 6)
        if results else None,
        "failure_reasons": failures,
        "out_of_profile_cases": sum(row["profile_expectation"] == "out_of_profile" for row in rows),
        "discriminative_power": discrimination,
        **summarize_domain_restricted_origins(discrimination),
    }


def classify_discrimination(buggy: str | None, fixed: str | None) -> str:
    if fixed == "refuted":
        return "overstrict"
    if fixed == "proven":
        if buggy == "refuted":
            return "discriminates"
        if buggy == "proven":
            return "vacuous_or_weak"
    return "inconclusive"


def _domain_restricted_failure(reason: str) -> dict:
    return {
        "status": "not_transplantable",
        "reason": reason,
        "discriminates": None,
        "classification": classify_discrimination(None, None),
        "targets": {},
    }


def _verify_domain_restricted_pair(paired: dict, targets: dict[str, str], case_id: str, origin: str,
                                   workspace: Path, mumei_bin: Path,
                                   auto_mm_dir: Path | None) -> dict:
    mismatches = [
        f"{variant}: {result['reason']}"
        for variant, result in paired.items() if result["status"] != "transplanted"
    ]
    if mismatches:
        return _domain_restricted_failure("; ".join(mismatches))

    restricted = {
        variant: restrict_to_projection_domain(result["transplanted_source"], targets[variant])
        for variant, result in paired.items()
    }
    mismatches = [
        f"{variant}: {result['reason']}"
        for variant, result in restricted.items() if result["status"] != "transplanted"
    ]
    if mismatches:
        return _domain_restricted_failure("; ".join(mismatches))

    verified = {}
    for variant, result in restricted.items():
        filename = f"from_{origin}_onto_{variant}.mm"
        relative = Path("transplanted_domain_restricted") / case_id / filename
        module_path = workspace / relative
        source = result["transplanted_source"]
        write_source(module_path, source)
        if auto_mm_dir is not None:
            write_source(auto_mm_dir / relative, source)
        verification_work = workspace / "verify_domain_restricted" / case_id / Path(filename).stem
        verification_work.mkdir(parents=True)
        verified[variant] = verify_modules(
            [module_path], verification_work, child_environment(verification_work, mumei_bin),
            workspace, mumei_bin, "not_produced", report_parse_errors=True,
        )["modules"][0]
    outcomes = {variant: verified[variant]["result"]["outcome"] for variant in VARIANTS}
    classification = classify_discrimination(outcomes["buggy"], outcomes["fixed"])
    return {
        "status": "transplanted",
        "reason": None,
        "discriminates": classification == "discriminates",
        "classification": classification,
        "targets": verified,
    }


def generated_signature_match(variant: dict, signature: str) -> bool | None:
    auto = variant["auto_mm"]
    if auto["source"] is not None:
        if auto["verify_outcome"] == "parse_error":
            return None
        try:
            atoms = projection_atoms(auto["source"])
        except ValueError:
            return None
        name = signature.split("(", 1)[0]
        return [atom_signature(atom) for atom in atoms if atom["name"] == name] == [signature]
    if auto["extract_exit_code"] == 1 and any(
        (json_object(line) or {}).get("error") == "signature_mismatch"
        for line in variant["extract_spec"]["stderr"].splitlines()
    ):
        return False
    return None


def summarize_signature_anchored(rows: list[dict], discrimination: dict, signatures: dict[str, str]) -> dict:
    cases = {}
    for row in rows:
        case_id = row["case_id"]
        if case_id not in signatures:
            continue
        signature = signatures[case_id]
        variants = row["variants"]
        origins = {}
        for origin in VARIANTS:
            variant = variants[origin]
            measurement = discrimination[case_id][origin]
            targets = measurement.get("targets", {})
            outcomes = {
                target: targets[target]["result"]["outcome"] if target in targets else None
                for target in VARIANTS
            }
            restricted_targets = measurement.get("domain_restricted", {}).get("targets", {})
            restricted_outcomes = {
                target: restricted_targets[target]["result"]["outcome"] if target in restricted_targets else None
                for target in VARIANTS
            }
            origins[origin] = {
                "generated": variant["auto_mm"]["generated"],
                "signature_match": generated_signature_match(variant, signature),
                "transplantable": measurement["status"] == "transplanted",
                "verify_outcomes": outcomes,
                "classification": classify_discrimination(**outcomes),
                "verify_outcomes_domain_restricted": restricted_outcomes,
                "classification_domain_restricted": measurement.get("domain_restricted", {}).get(
                    "classification", classify_discrimination(**restricted_outcomes),
                ),
            }
        cases[case_id] = {
            "target_signature": signature,
            "human_contract_verify_outcomes": {
                variant: variants[variant]["mumei_verify_manual"]["modules"][0]["result"]["outcome"]
                for variant in VARIANTS
            },
            "origins": origins,
        }
    return {"in_profile_cases": len(signatures), "cases": cases}


def run_intent_origin(case: dict, corpus: Path, workspace: Path, agent_bin: Path,
                      mumei_bin: Path, *, llm_config: dict, mumei_repo: Path | None,
                      auto_mm_dir: Path | None, target_signature: str) -> dict:
    intent = case["intent"]
    intent_path = corpus / intent["file"]
    work = workspace / f"{case['case_id']}-intent"
    work.mkdir()
    shutil.copyfile(intent_path, work / "intent.md")
    command = [
        str(agent_bin), "extract-spec", "--text-file", "intent.md", "--output", "spec.json",
        "--generate", "--generate-output", "auto/intent.mm",
    ]
    if mumei_repo is not None:
        command.extend(("--mumei-repo", str(mumei_repo.absolute())))
    command.extend(("--target-signature", target_signature))
    redactions = (llm_config["api_key"],) if llm_config["api_key"] else ()

    def prepare_output_directory() -> None:
        os.mkdir(work / "auto")

    extract = run_command(
        command,
        work,
        child_environment(work, mumei_bin, llm_config=llm_config),
        workspace,
        timeout=llm_config["timeout"],
        redactions=redactions,
        preexec_fn=prepare_output_directory,
    )
    generated_path = work / "auto/intent.mm"
    source = None
    if generated_path.is_file() and generated_path.stat().st_size > 0:
        source = generated_path.read_text(encoding="utf-8", errors="replace")
        if redactions:
            source = _redact_text(source, workspace, redactions)
        if auto_mm_dir is not None:
            write_source(auto_mm_dir / "generated" / case["case_id"] / "intent.mm", source)
    generated = source is not None
    failure_reason = None
    if extract["process_status"] != "exited":
        failure_reason = extract["process_status"]
    elif extract["exit_code"] != 0:
        lines = extract["stderr"].strip().splitlines()
        failure_reason = (lines or [f"extract-spec exited {extract['exit_code']}"])[-1][:300]
    elif not generated:
        failure_reason = "no_mm_produced"

    signature_match = generated_signature_match({
        "auto_mm": {
            "source": source,
            "verify_outcome": None,
            "extract_exit_code": extract["exit_code"],
        },
        "extract_spec": {"stderr": extract["stderr"]},
    }, target_signature)
    targets = {
        variant: (corpus / case["human_contracts"][variant]).read_text(encoding="utf-8")
        for variant in VARIANTS
    }
    paired = {
        variant: transplant_contracts(source, target) if source is not None else {
            "status": "not_transplantable", "reason": failure_reason or "no generated .mm",
            "transplanted_source": None,
        }
        for variant, target in targets.items()
    }
    transplantable = all(result["status"] == "transplanted" for result in paired.values())
    outcomes = {variant: None for variant in VARIANTS}
    if transplantable:
        for variant, result in paired.items():
            filename = f"from_intent_onto_{variant}.mm"
            work_dir = workspace / "transplanted" / case["case_id"] / Path(filename).stem
            module_path = work_dir / filename
            transplanted_source = result["transplanted_source"]
            write_source(module_path, transplanted_source)
            if auto_mm_dir is not None:
                write_source(auto_mm_dir / "transplanted" / case["case_id"] / filename, transplanted_source)
            verification = verify_modules(
                [module_path], work_dir, child_environment(work_dir, mumei_bin),
                workspace, mumei_bin, "not_produced", report_parse_errors=True,
            )["modules"][0]
            outcomes[variant] = verification["result"]["outcome"]
    domain_restricted = _verify_domain_restricted_pair(
        paired, targets, case["case_id"], "intent", workspace, mumei_bin, auto_mm_dir,
    )
    domain_restricted_targets = domain_restricted["targets"]
    return {
        "case_id": case["case_id"],
        "intent_file": intent["file"],
        "intent_sha256": digest(intent_path),
        "extract_exit_code": extract["exit_code"],
        "extract_failure_reason": failure_reason,
        "seconds": extract["seconds"],
        "generated": generated,
        "signature_match": signature_match,
        "transplantable": transplantable,
        "buggy_status": outcomes["buggy"],
        "fixed_status": outcomes["fixed"],
        "classification": classify_discrimination(outcomes["buggy"], outcomes["fixed"]),
        "buggy_status_domain_restricted": (
            domain_restricted_targets["buggy"]["result"]["outcome"]
            if "buggy" in domain_restricted_targets else None
        ),
        "fixed_status_domain_restricted": (
            domain_restricted_targets["fixed"]["result"]["outcome"]
            if "fixed" in domain_restricted_targets else None
        ),
        "classification_domain_restricted": domain_restricted["classification"],
    }


def summarize_intent_origin(rows: list[dict]) -> dict:
    classifications = ("discriminates", "vacuous_or_weak", "overstrict", "inconclusive")
    counts = {classification: 0 for classification in classifications}
    restricted_counts = {classification: 0 for classification in classifications}
    for row in rows:
        counts[row["classification"]] += 1
        restricted_counts[row.get("classification_domain_restricted", "inconclusive")] += 1
    restricted_case_ids = [
        row["case_id"] for row in rows
        if row.get("classification_domain_restricted") == "discriminates"
    ]
    return {
        "rows": rows,
        "summary": {
            "generated_count": sum(row["generated"] is True for row in rows),
            "signature_match_count": sum(row["signature_match"] is True for row in rows),
            "transplantable_count": sum(row["transplantable"] is True for row in rows),
            "classification_counts": counts,
            "discriminating_case_ids": [
                row["case_id"] for row in rows if row["classification"] == "discriminates"
            ],
            "classification_counts_domain_restricted": restricted_counts,
            "discriminating_count_domain_restricted": len(restricted_case_ids),
            "discriminating_case_ids_domain_restricted": restricted_case_ids,
        },
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    llm_config = resolve_llm_config(args, parser)
    if args.auto_mm_dir is not None:
        directory = args.auto_mm_dir
        if directory.is_symlink() or (
            directory.exists() and (not directory.is_dir() or any(directory.iterdir()))
        ):
            parser.error("--auto-mm-dir must be a new or empty directory (not a symlink)")
    mumei_bin, agent_bin = args.mumei_bin.absolute(), args.mumei_agent_bin.absolute()
    for binary in (mumei_bin, agent_bin):
        if not binary.is_file() or not os.access(binary, os.X_OK):
            parser.error(f"not an executable file: {binary}")
    corpus = ROOT / "lane_d"
    manifest = corpus / "manifest.json"
    cases = json.loads(manifest.read_text(encoding="utf-8"))["cases"]
    signatures = {}
    if args.intent_origin:
        for case in cases:
            intent = case.get("intent")
            if case["profile_expectation"] != "in_profile":
                if "intent" in case:
                    parser.error(f"{case['case_id']}: out-of-profile cases must not have intent input")
                continue
            if not isinstance(intent, dict):
                parser.error(f"{case['case_id']}: in-profile case is missing intent metadata")
            if not isinstance(intent.get("file"), str) or not isinstance(intent.get("sources"), list):
                parser.error(f"{case['case_id']}: intent metadata must include file and sources")
            if intent.get("revision") != case.get("buggy_revision"):
                parser.error(f"{case['case_id']}: intent revision must match the pre-fix buggy revision")
            intent_path = (corpus / intent["file"]).resolve()
            try:
                intent_path.relative_to(corpus.resolve())
            except ValueError:
                parser.error(f"{case['case_id']}: intent file must be within the Lane D corpus")
            if not intent_path.is_file():
                parser.error(f"{case['case_id']}: intent file does not exist: {intent['file']}")
    if args.anchor_signature:
        for case in cases:
            if case["profile_expectation"] == "in_profile":
                try:
                    signatures[case["case_id"]] = shared_projection_signature(case, corpus)
                except (KeyError, OSError, ValueError) as error:
                    parser.error(f"{case['case_id']}: cannot anchor projection signature: {error}")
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
    auto_mm_summary = None
    intent_origin_result = None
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
                if args.llm_generate:
                    result["llm_arm"]["auto_mm"] = summarize_auto_mm([], {})
                    if args.anchor_signature:
                        result["llm_arm"]["auto_mm"]["signature_anchored"] = summarize_signature_anchored(
                            [], {}, signatures,
                        )
                if args.intent_origin:
                    result["intent_origin"] = summarize_intent_origin([])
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
                                     llm_config=llm_config, llm_generate=bool(args.llm_generate),
                                     mumei_repo=args.mumei_repo, auto_mm_dir=args.auto_mm_dir,
                                     target_signature=signatures.get(case["case_id"]))
                for variant in VARIANTS
            }}
            for case in cases
        ]
        if args.llm_generate:
            discrimination = measure_discrimination(rows, corpus, workspace, mumei_bin, args.auto_mm_dir)
            auto_mm_summary = summarize_auto_mm(rows, discrimination)
            if args.anchor_signature:
                auto_mm_summary["signature_anchored"] = summarize_signature_anchored(rows, discrimination, signatures)
        if args.intent_origin:
            intent_rows = [
                run_intent_origin(
                    case, corpus, workspace, agent_bin, mumei_bin,
                    llm_config=llm_config,
                    mumei_repo=args.mumei_repo,
                    auto_mm_dir=args.auto_mm_dir,
                    target_signature=signatures[case["case_id"]],
                )
                for case in cases if case["profile_expectation"] == "in_profile"
            ]
            intent_origin_result = summarize_intent_origin(intent_rows)
    if llm_config is not None:
        llm_arm = summarize_llm_arm(rows, llm_config, preflight_meta)
        if auto_mm_summary is not None:
            llm_arm["auto_mm"] = auto_mm_summary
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
    if intent_origin_result is not None:
        result["intent_origin"] = intent_origin_result
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"Wrote Lane D results: {args.output}")
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
