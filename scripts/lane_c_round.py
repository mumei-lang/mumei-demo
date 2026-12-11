#!/usr/bin/env python3
"""Pre-registered Lane C (LLM-mode specimen audit) re-measurement round driver.

Run mode invokes `scripts/run_specimen_audits.py --with-llm <specimen>` inside a
scratch worktree of this repository, once per attempt, under a fixed retry cap.
Every invocation (exit code, timing, stdout/stderr) is logged into the round
directory; the first complete successful invocation of a specimen is the only
data set kept for it, and a specimen is never re-audited after a success.
Specimens that exhaust the cap are recorded `not_measured`, never dropped.
The canonical committed `specimens/*/audit/with-llm/` artifacts are never
written: the round is a new, self-contained evidence directory, so earlier
round records stay byte-identical.

`--summarize` derives per-specimen rows and symmetric cohort comparisons against
the pre-P0 baseline and the previous round (both read from git revisions, with
blob ids recorded), plus a sha256 manifest of every round file.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import json
import math
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from run_specimen_audits import (  # noqa: E402
    LLM_PROVENANCE_BINDING_SCHEMA as LLM_PROVENANCE_BINDING_SCHEMA,
    LLM_PROVENANCE_CAPTURE_SCHEMA as LLM_PROVENANCE_CAPTURE_SCHEMA,
    LLM_PROVENANCE_CAPTURE_SCHEMA_BY_BINDING_SCHEMA,
    LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION,
    LLM_PROVENANCE_CAPTURE_SCHEMA_V1,
    LLM_PROVENANCE_EVIDENCE_BOUNDARY,
    agent_supports_llm_provenance_schema,
    validate_llm_provenance_schema_version,
    LLM_PROVENANCE_JSON_SIDECAR,
    LLM_PROVENANCE_MARKDOWN_SIDECAR,
    _agent_setting,
    light_validate_llm_provenance_sidecar,
    llm_provenance_call_consistency_problems,
    llm_settings,
    load_llm_provenance_validator,
)

# Pre-registered protocol constants. Changing any of them after a round's
# first invocation is a protocol change and requires a new round.
DEFAULT_MAX_ATTEMPTS = 10
DEFAULT_JOBS = 4
DEFAULT_TIMEOUT = 900
PRIOR_NOT_MEASURED = (
    "specimens/rust/rs-01-bank-core",
    "specimens/solidity/sol-03-staking-rewards",
    "specimens/go/go-01-inventory-api",
    "specimens/go/go-03-auth-gateway",
    "specimens/typescript/ts-03-invoice-cli",
)
SECRET_ENV_NAMES = ("LLM_API_KEY", "OPENAI_API_KEY")
MANIFEST_NAME = "MANIFEST.sha256"
WITH_LLM = Path("audit") / "with-llm"

Invoke = Callable[[list[str], Path, int], tuple[int, str, str]]


def utc_now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def discover_specimens(root: Path) -> list[str]:
    return sorted(p.parent.relative_to(root).as_posix()
                  for p in (root / "specimens").glob("*/*/DEFECTS.json"))


def redact_paths(text: str, replacements: dict[str, str]) -> str:
    for raw, label in sorted(replacements.items(), key=lambda kv: -len(kv[0])):
        if raw:
            text = text.replace(raw, label)
    return text


def secret_values(env: dict[str, str] | None = None) -> list[str]:
    env = os.environ if env is None else env
    return [v for v in (env.get(name, "") for name in SECRET_ENV_NAMES) if len(v) >= 8]


def contains_secret(texts: list[str], secrets: list[str]) -> bool:
    return any(value in text for text in texts for value in secrets)


def failure_signature(stderr: str) -> str | None:
    lines = [ln.strip() for ln in stderr.splitlines() if ln.strip()]
    return lines[-1][:500] if lines else None


def audits_without_llm_calls(out_dir: Path) -> list[str]:
    """Audit reports under `out_dir` that record no LLM call. mumei-agent
    falls back to its deterministic path when every LLM request fails (for
    example a provider spend limit) and still exits 0, so such an audit is not
    an LLM-mode measurement."""
    missing = []
    for path in sorted(out_dir.rglob("audit.json")):
        usage = json.loads(path.read_text(encoding="utf-8")).get("llm_usage") or {}
        if not usage.get("calls"):
            missing.append(path.relative_to(out_dir).as_posix())
    return missing


def default_invoke(cmd: list[str], cwd: Path, timeout: int) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        out = exc.stdout.decode() if isinstance(exc.stdout, bytes) else (exc.stdout or "")
        err = exc.stderr.decode() if isinstance(exc.stderr, bytes) else (exc.stderr or "")
        return 124, out, err + f"\ndriver timeout after {timeout}s"
    return proc.returncode, proc.stdout, proc.stderr


def load_attempts(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    return [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]


def runner_command(rel: str, mumei_bin: str, agent_repo: str, mumei_repo: str,
                   audit_timeout: int, python: str = sys.executable,
                   llm_provenance: bool = False, llm_provenance_schema_version: int = 1) -> list[str]:
    if llm_provenance:
        validate_llm_provenance_schema_version(llm_provenance_schema_version)
    cmd = [python, "scripts/run_specimen_audits.py", "--with-llm",
           "--mumei-bin", mumei_bin, "--mumei-agent-repo", agent_repo,
           "--mumei-repo", mumei_repo, "--timeout", str(audit_timeout)]
    if llm_provenance:
        cmd.append("--llm-provenance")
        if llm_provenance_schema_version != 1:
            cmd.extend(["--llm-provenance-schema-version", str(llm_provenance_schema_version)])
    cmd.append(rel)
    return cmd


def provenance_sidecar_specs(out_dir: Path) -> list[tuple[str, Path, str]]:
    specs = [
        ("audit.json", out_dir / LLM_PROVENANCE_JSON_SIDECAR, LLM_PROVENANCE_JSON_SIDECAR),
        ("audit.md", out_dir / LLM_PROVENANCE_MARKDOWN_SIDECAR, LLM_PROVENANCE_MARKDOWN_SIDECAR),
    ]
    fixed = out_dir / "fixed"
    if (fixed / "audit.json").is_file():
        specs.extend([
            ("fixed/audit.json", fixed / LLM_PROVENANCE_JSON_SIDECAR,
             f"fixed/{LLM_PROVENANCE_JSON_SIDECAR}"),
            ("fixed/audit.md", fixed / LLM_PROVENANCE_MARKDOWN_SIDECAR,
             f"fixed/{LLM_PROVENANCE_MARKDOWN_SIDECAR}"),
        ])
    return specs


def _object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite_json_constant(value: str) -> object:
    raise ValueError(f"non-finite JSON constant {value!r}")


def _strict_sidecar_json_loads(line: str) -> object:
    return json.loads(line, object_pairs_hook=_object_without_duplicate_keys,
                      parse_constant=_reject_nonfinite_json_constant)


def light_validate_provenance_sidecar(path: Path) -> list[str]:
    return light_validate_llm_provenance_sidecar(path)


def llm_provenance_artifact_problems(out_dir: Path, agent_repo: Path | None = None) -> list[str]:
    coverage_path = out_dir / "coverage.json"
    try:
        coverage = _strict_sidecar_json_loads(coverage_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError, json.JSONDecodeError):
        return ["coverage.json unavailable for provenance binding"]
    binding_keys = {"schema", "capture_schema", "evidence_boundary", "artifacts"}
    if not isinstance(coverage, dict):
        return ["coverage.json lacks an exact provenance binding"]
    binding = coverage.get("llm_provenance")
    if not isinstance(binding, dict) or set(binding) != binding_keys:
        return ["coverage.json lacks an exact provenance binding"]
    expected_capture_schema = LLM_PROVENANCE_CAPTURE_SCHEMA_BY_BINDING_SCHEMA.get(binding.get("schema"))
    if expected_capture_schema is None:
        return ["coverage.json lacks an exact provenance binding"]
    if binding.get("capture_schema") != expected_capture_schema:
        return ["provenance binding capture schema mismatch"]
    if binding.get("evidence_boundary") != LLM_PROVENANCE_EVIDENCE_BOUNDARY:
        return ["provenance binding evidence boundary mismatch"]
    meta = coverage.get("meta")
    if not isinstance(meta, dict) or meta.get("llm_provenance_capture") is not True:
        return ["coverage meta does not pin llm_provenance_capture"]
    if "llm_provenance_capture_schema" not in meta:
        if expected_capture_schema != LLM_PROVENANCE_CAPTURE_SCHEMA_V1:
            return ["coverage meta does not pin the non-v1 provenance capture schema"]
    elif meta.get("llm_provenance_capture_schema") != expected_capture_schema:
        return ["coverage meta provenance capture schema mismatch"]
    artifacts = binding.get("artifacts")
    if not isinstance(artifacts, list):
        return ["provenance binding artifacts are not a list"]
    by_output = {row.get("output"): row for row in artifacts if isinstance(row, dict)}
    problems = []
    specs = provenance_sidecar_specs(out_dir)
    expected_outputs = {output for output, _, _ in specs}
    if (set(by_output) != expected_outputs or len(by_output) != len(artifacts)
            or len(artifacts) != len(expected_outputs)):
        problems.append("coverage provenance artifact output set mismatch")
    expected_paths = {path.resolve() for _, path, _ in specs}
    for path in out_dir.rglob("llm-provenance*.jsonl"):
        if path.resolve() not in expected_paths:
            problems.append(f"unbound provenance sidecar {path.relative_to(out_dir).as_posix()}")
    validator = load_llm_provenance_validator(agent_repo) if agent_repo is not None else None
    artifact_keys = {"output", "path", "sha256", "bytes", "run_id", "event_count"}
    for row in artifacts:
        if not isinstance(row, dict) or set(row) != artifact_keys:
            problems.append("coverage provenance artifact exact key set violation")
            break
    for output, path, relative in specs:
        label = f"{output} provenance"
        if not path.is_file():
            problems.append(f"{label}: missing {relative}")
            continue
        sidecar_problems = light_validate_provenance_sidecar(path)
        if sidecar_problems:
            problems.append(f"{label}: {'; '.join(sidecar_problems[:2])}")
            continue
        if validator is not None:
            authoritative = validator(path.read_bytes())
            if authoritative:
                problems.append(f"{label}: agent validator: {'; '.join(authoritative[:2])}")
                continue
        if output.endswith("audit.json"):
            consistency = llm_provenance_call_consistency_problems(path, out_dir / output)
            if consistency:
                problems.append(f"{label}: {'; '.join(consistency[:2])}")
                continue
        row = by_output.get(output)
        if row is None:
            problems.append(f"{label}: missing coverage digest binding")
            continue
        data = path.read_bytes()
        rows = [_strict_sidecar_json_loads(line) for line in data.decode("utf-8").splitlines()]
        expected = {
            "path": relative,
            "sha256": sha256_bytes(data),
            "bytes": len(data),
            "run_id": rows[0].get("run_id"),
            "event_count": rows[-1].get("event_count"),
        }
        for key, value in expected.items():
            if row.get(key) != value:
                problems.append(f"{label}: coverage binding {key} mismatch")
    return problems


def measure_specimen(rel: str, round_dir: Path, worktree: Path, cmd: list[str],
                     max_attempts: int, invocation_timeout: int, replacements: dict[str, str],
                     secrets: list[str], invoke: Invoke = default_invoke,
                     agent_repo: Path | None = None) -> dict:
    """Attempt one specimen until its first complete success or the cap.

    Resumable: a recorded success is never re-run, recorded failures count
    toward the cap."""
    log_dir = round_dir / "invocations" / rel
    log_dir.mkdir(parents=True, exist_ok=True)
    attempts_path = log_dir / "attempts.jsonl"
    attempts = load_attempts(attempts_path)
    recorded = {a["attempt"] for a in attempts}
    for marker in sorted(log_dir.glob("attempt-*.started")):
        n = int(marker.stem.split("-")[1])
        if n not in recorded:
            # An attempt that started but never recorded its outcome (driver
            # killed mid-invocation) still consumed provider calls: it counts.
            row = {"specimen": rel, "attempt": n, "started_at": marker.read_text(encoding="utf-8").strip(),
                   "ended_at": None, "seconds": None, "exit_code": None, "outcome": "failed",
                   "failure_signature": "interrupted: driver stopped before the attempt finished",
                   "stdout_sha256": None, "stderr_sha256": None}
            with attempts_path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row, sort_keys=True) + "\n")
            attempts.append(row)
            # The killed attempt may have left an unscanned artifact copy.
            for stale in artifact_dirs(round_dir, rel):
                shutil.rmtree(stale, ignore_errors=True)
        marker.unlink()
    if any(a["outcome"] == "success" for a in attempts):
        return {"specimen": rel, "status": "measured", "attempts": len(attempts)}
    out_dir = worktree / rel / WITH_LLM
    for n in range(len(attempts) + 1, max_attempts + 1):
        if out_dir.exists():
            shutil.rmtree(out_dir)
        started_at, t0 = utc_now(), time.monotonic()
        marker = log_dir / f"attempt-{n:02d}.started"
        marker.write_text(started_at + "\n", encoding="utf-8")
        rc, stdout, stderr = invoke(cmd, worktree, invocation_timeout)
        seconds = round(time.monotonic() - t0, 1)
        stdout, stderr = redact_paths(stdout, replacements), redact_paths(stderr, replacements)
        if contains_secret([stdout, stderr], secrets):
            raise SystemExit(f"{rel} attempt {n}: runner output contained a provider key value; nothing written")
        out_path, err_path = log_dir / f"attempt-{n:02d}.stdout", log_dir / f"attempt-{n:02d}.stderr"
        out_path.write_text(stdout, encoding="utf-8")
        err_path.write_text(stderr, encoding="utf-8")
        coverage = out_dir / "coverage.json"
        success = rc == 0 and coverage.is_file()
        signature = None if success else (failure_signature(stderr) or f"exit {rc}")
        if success and (no_llm := audits_without_llm_calls(out_dir)):
            success = False
            signature = f"no LLM calls recorded in {', '.join(no_llm)}"
        if success and "--llm-provenance" in cmd:
            provenance_problems = llm_provenance_artifact_problems(out_dir, agent_repo)
            if provenance_problems:
                success = False
                signature = f"invalid LLM provenance evidence: {'; '.join(provenance_problems[:3])}"
        row = {
            "specimen": rel,
            "attempt": n,
            "started_at": started_at,
            "ended_at": utc_now(),
            "seconds": seconds,
            "exit_code": rc,
            "outcome": "success" if success else "failed",
            "failure_signature": signature,
            "stdout_sha256": sha256_bytes(stdout.encode()),
            "stderr_sha256": sha256_bytes(stderr.encode()),
        }
        if success:
            # Redact and scan in a staging directory, then rename: the
            # manifest only covers artifacts/<rel>, never an unscanned copy.
            dest, staging = artifact_dirs(round_dir, rel)
            source_files = sorted(p for p in out_dir.rglob("*") if p.is_file())
            raw_texts = [p.read_text(encoding="utf-8") for p in source_files]
            texts = [redact_paths(text, replacements) for text in raw_texts]
            if contains_secret(raw_texts, secrets) or contains_secret(texts, secrets):
                raise SystemExit(f"{rel} attempt {n}: an audit artifact contained a provider key value; not vendored")
            for d in (dest, staging):
                if d.exists():
                    shutil.rmtree(d)
            shutil.copytree(out_dir, staging)
            copied = sorted(p for p in staging.rglob("*") if p.is_file())
            for p, text in zip(copied, texts):
                p.write_text(text, encoding="utf-8")
            staging.rename(dest)
        with attempts_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, sort_keys=True) + "\n")
        marker.unlink()
        if success:
            return {"specimen": rel, "status": "measured", "attempts": n}
    return {"specimen": rel, "status": "not_measured", "attempts": max_attempts}


def artifact_dirs(round_dir: Path, rel: str) -> tuple[Path, Path]:
    dest = round_dir / "artifacts" / rel
    return dest, dest.with_name(dest.name + ".staging")


def resolve_bin(name: str) -> str:
    """Absolute path of the binary the runner will execute (PATH lookup for
    a bare name), so its hash pins the build actually used."""
    if os.sep not in name:
        found = shutil.which(name)
        if not found:
            raise SystemExit(f"{name}: not found on PATH")
        return str(Path(found).resolve())
    return str(Path(name).resolve())


def normalize_specimen(worktree: Path, raw: str) -> str:
    path = Path(raw)
    resolved = (path if path.is_absolute() else worktree / path).resolve()
    try:
        rel = resolved.relative_to(worktree).as_posix()
    except ValueError:
        raise SystemExit(f"{raw}: not inside {worktree}") from None
    if not (worktree / rel / "DEFECTS.json").is_file():
        raise SystemExit(f"{raw}: not a specimen in {worktree}")
    return rel


def git_rev(path: Path) -> str | None:
    try:
        return subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return None


def agent_supports_temperature(agent_repo: Path) -> bool:
    """mumei-agent reads LLM_TEMPERATURE only from the commit that registered
    it (mumei-agent#1679); an older checkout would silently ignore it."""
    ref = agent_repo / "agent" / "env_reference.py"
    return ref.is_file() and '"LLM_TEMPERATURE"' in ref.read_text(encoding="utf-8")


def agent_supports_llm_provenance(agent_repo: Path) -> bool:
    """mumei-agent exposes --llm-provenance-output only after mumei-agent#1729."""
    return agent_supports_llm_provenance_schema(agent_repo, 1)


def worktree_supports_llm_provenance_schema(worktree: Path, schema_version: int) -> bool:
    """Whether the specimen-runner checkout can execute the requested capture schema."""
    if type(schema_version) is not int or schema_version not in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION:
        return False
    if schema_version == 1:
        return True
    runner = worktree / "scripts" / "run_specimen_audits.py"
    if not runner.is_file():
        return False
    text = runner.read_text(encoding="utf-8")
    if schema_version == 2:
        return ('"--llm-provenance-schema-version"' in text
                and "mumei-demo.lane-c-llm-provenance-binding/v1" in text
                and "mumei-agent.llm-provenance/v2" in text)
    return False


def requested_llm_provenance(args: argparse.Namespace, run_path: Path) -> bool:
    """Default new rounds to capture while preserving pre-capture round resumes."""
    if args.llm_provenance is not None:
        return args.llm_provenance
    if run_path.is_file():
        try:
            previous = json.loads(run_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return True
        protocol = previous.get("protocol") or {}
        if "llm_provenance_capture" in protocol:
            return bool(protocol["llm_provenance_capture"])
        try:
            return "--llm-provenance" in shlex.split(str(protocol.get("command", "")))
        except ValueError:
            return False
    return True


def requested_llm_provenance_schema_version(args: argparse.Namespace, run_path: Path, capture: bool) -> int:
    """Resolve the capture schema version while preserving pre-key round resumes."""
    if not capture:
        return 1
    if args.llm_provenance_schema_version is not None:
        return args.llm_provenance_schema_version
    if run_path.is_file():
        try:
            protocol = (json.loads(run_path.read_text(encoding="utf-8")).get("protocol") or {})
        except json.JSONDecodeError:
            return 1
        value = protocol.get("llm_provenance_schema_version")
        if type(value) is int and value in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION:
            return value
        try:
            words = shlex.split(str(protocol.get("command", "")))
        except ValueError:
            return 1
        if "--llm-provenance-schema-version" in words:
            index = words.index("--llm-provenance-schema-version")
            try:
                value = int(words[index + 1])
            except (IndexError, ValueError):
                return 1
            if value in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION:
                return value
    return 1


def record_llm_provenance_schema_key(args: argparse.Namespace, run_path: Path, capture: bool, version: int) -> bool:
    """Whether the round protocol explicitly records the capture schema version."""
    if not capture:
        return False
    if version != 1 or args.llm_provenance_schema_version is not None:
        return True
    if run_path.is_file():
        try:
            protocol = (json.loads(run_path.read_text(encoding="utf-8")).get("protocol") or {})
        except json.JSONDecodeError:
            return False
        return "llm_provenance_schema_version" in protocol
    return False


def record_llm_provenance_key(args: argparse.Namespace, run_path: Path, capture: bool) -> bool:
    """Whether the round protocol explicitly records the capture decision.

    Pre-capture rounds predate this key, so their inferred absence must remain
    shape-compatible. New explicit and capture-enabled rounds record it.
    """
    if capture or args.llm_provenance is not None:
        return True
    if run_path.is_file():
        try:
            protocol = (json.loads(run_path.read_text(encoding="utf-8")).get("protocol") or {})
        except json.JSONDecodeError:
            return False
        return "llm_provenance_capture" in protocol
    return False


def cmd_run(args: argparse.Namespace, invoke: Invoke = default_invoke) -> int:
    round_dir = Path(args.round_dir).resolve()
    worktree = Path(args.worktree).resolve()
    agent_repo = str(Path(args.mumei_agent_repo).resolve())
    mumei_repo = str(Path(args.mumei_repo).resolve())
    mumei_bin = resolve_bin(args.mumei_bin or os.environ.get("MUMEI_BIN")
                            or str(Path(mumei_repo) / "target" / "debug" / "mumei"))
    specimens = [normalize_specimen(worktree, s) for s in args.specimens] or discover_specimens(worktree)
    if len(set(specimens)) != len(specimens):
        raise SystemExit("duplicate specimen after path normalization")
    secrets = secret_values()
    if not secrets:
        raise SystemExit("no provider key set (LLM_API_KEY/OPENAI_API_KEY); refusing to start a with-LLM round")
    if args.llm_temperature is not None:
        if not (math.isfinite(args.llm_temperature) and args.llm_temperature >= 0):
            raise SystemExit(f"--llm-temperature {args.llm_temperature}: expected a finite number >= 0")
        if not agent_supports_temperature(Path(agent_repo)):
            raise SystemExit(f"{agent_repo}: mumei-agent has no LLM_TEMPERATURE setting; "
                             "--llm-temperature would be ignored")
        # The runner passes os.environ to the audit, and an environment value
        # takes precedence over the agent's .env (python-dotenv, no override).
        os.environ["LLM_TEMPERATURE"] = format(args.llm_temperature, "g")
    round_dir.mkdir(parents=True, exist_ok=True)
    replacements = {str(worktree): "<worktree>", agent_repo: "<mumei-agent>", mumei_repo: "<mumei>",
                    mumei_bin: "<mumei-bin>", sys.executable: "<python>", str(Path.home()): "<home>"}
    run_path = round_dir / "run.json"
    llm_provenance = requested_llm_provenance(args, run_path)
    if args.llm_provenance_schema_version is not None and not llm_provenance:
        raise SystemExit("--llm-provenance-schema-version requires provenance capture")
    llm_provenance_schema_version = requested_llm_provenance_schema_version(args, run_path, llm_provenance)
    if llm_provenance and not worktree_supports_llm_provenance_schema(worktree, llm_provenance_schema_version):
        raise SystemExit(f"{worktree}: mumei-demo runner lacks LLM provenance schema "
                         f"v{llm_provenance_schema_version} support; refusing a provenance-capturing round")
    if llm_provenance and not agent_supports_llm_provenance_schema(Path(agent_repo), llm_provenance_schema_version):
        raise SystemExit(f"{agent_repo}: mumei-agent lacks LLM provenance schema "
                         f"v{llm_provenance_schema_version} support; refusing a provenance-capturing round")
    protocol = {
        "max_attempts": args.max_attempts,
        "jobs": args.jobs,
        "audit_timeout": args.timeout,
        "invocation_timeout": args.invocation_timeout,
        "specimens": specimens,
        "prior_not_measured": list(PRIOR_NOT_MEASURED),
        "command": redact_paths(" ".join(runner_command("<specimen>", mumei_bin, agent_repo,
                                                        mumei_repo, args.timeout,
                                                        llm_provenance=llm_provenance,
                                                        llm_provenance_schema_version=llm_provenance_schema_version)),
                                 replacements),
    }
    if record_llm_provenance_key(args, run_path, llm_provenance):
        protocol["llm_provenance_capture"] = llm_provenance
    if record_llm_provenance_schema_key(args, run_path, llm_provenance, llm_provenance_schema_version):
        protocol["llm_provenance_schema_version"] = llm_provenance_schema_version
    if args.llm_temperature is not None:
        protocol["llm_temperature"] = args.llm_temperature
    llm = llm_settings(Path(agent_repo))
    version = subprocess.run([mumei_bin, "--version"], capture_output=True, text=True).stdout.strip()
    pins = {
                "mumei_demo_commit": git_rev(worktree),
                "mumei_agent_commit": git_rev(Path(agent_repo)),
                "mumei_commit": git_rev(Path(mumei_repo)),
                "mumei_version": version,
                "llm_model": llm["llm_model"],
                "llm_base_url_host": llm["llm_endpoint"],
                "llm_key_set": True,
                "openai_api_key_set": bool(os.environ.get("OPENAI_API_KEY")),
                "mumei_bin_sha256": sha256_bytes(Path(mumei_bin).read_bytes()) if Path(mumei_bin).is_file() else None,
    }
    temperature = _agent_setting(Path(agent_repo), "LLM_TEMPERATURE")
    if temperature:
        # Only a set temperature is pinned, so rounds recorded before the pin
        # existed still resume with an unchanged setup.
        pins["llm_temperature"] = temperature
    if run_path.is_file():
        previous = json.loads(run_path.read_text(encoding="utf-8"))
        if previous["protocol"] != protocol:
            raise SystemExit(f"{run_path}: protocol differs from the recorded round; start a new round")
        if previous["pins"] != pins:
            changed = sorted(k for k in set(previous["pins"]) | set(pins) if previous["pins"].get(k) != pins.get(k))
            raise SystemExit(f"{run_path}: tool/model pins differ from the recorded round ({', '.join(changed)}); "
                             "start a new round")
        run_doc = previous
        run_doc.setdefault("resumed_at", []).append(utc_now())
    else:
        run_doc = {"protocol": protocol, "pins": pins, "started_at": utc_now()}
    run_path.write_text(json.dumps(run_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    jobs = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        for rel in specimens:
            cmd = runner_command(rel, mumei_bin, agent_repo, mumei_repo, args.timeout,
                                 llm_provenance=llm_provenance,
                                 llm_provenance_schema_version=llm_provenance_schema_version)
            jobs.append(pool.submit(measure_specimen, rel, round_dir, worktree, cmd, args.max_attempts,
                                    args.invocation_timeout, replacements, secrets, invoke,
                                    Path(agent_repo)))
        results = [j.result() for j in jobs]
    run_doc["ended_at"] = utc_now()
    run_path.write_text(json.dumps(run_doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    for r in results:
        print(f"{r['specimen']}: {r['status']} after {r['attempts']} attempt(s)")
    return 0


def resolve_commit(repo: Path, rev: str) -> str:
    proc = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"{rev}: does not resolve to a commit in {repo}")
    return proc.stdout.strip()


def git_blob(repo: Path, rev: str, rel: str) -> tuple[str, bytes] | None:
    spec = f"{rev}:{rel}"
    proc = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", spec],
                          capture_output=True, text=True)
    if proc.returncode != 0:
        return None
    blob = proc.stdout.strip()
    data = subprocess.run(["git", "-C", str(repo), "cat-file", "blob", blob],
                          capture_output=True, check=True).stdout
    return blob, data


def coverage_counts(cov: dict) -> dict:
    c = cov["counts"]
    fixed = cov.get("fixed") or {}
    return {"detected": c["detected"], "total": c["total"],
            "function_flagged": c.get("function_flagged"), "missed": c.get("missed"),
            "fixed_false_alarms_raw": fixed.get("false_alarms")}


def extraction_profile(audit: dict) -> dict:
    files = audit.get("file_results") or []
    statuses: dict[str, int] = {}
    gaps = 0
    for fr in files:
        # Same fallback as mumei-agent's directory extraction summary.
        s = fr.get("extraction_status") or ("full" if fr.get("spec_extracted", True) else "failed")
        statuses[s] = statuses.get(s, 0) + 1
        gaps += len(fr.get("spec_extraction_gaps") or [])
    summary = audit.get("extraction_summary") or {}
    return {"directory_status": summary.get("status", "unreported"),
            "file_status_counts": dict(sorted(statuses.items())),
            "spec_extraction_gaps": gaps}


def sum_cohort(rows: list[dict], left: str, right: str, member: Callable[[dict], bool]) -> dict:
    picked = [r for r in rows if member(r)]
    out = {"specimens": [r["specimen"] for r in picked]}
    for side in (left, right):
        det = sum(r[side]["detected"] for r in picked)
        tot = sum(r[side]["total"] for r in picked)
        fa = [r[side]["fixed_false_alarms_raw"] for r in picked]
        out[side] = {"detected": det, "total": tot,
                     "rate": round(det / tot, 4) if tot else None,
                     "fixed_false_alarms_raw": sum(fa) if all(v is not None for v in fa) else None}
    return out


RESERVED_ROW_LABELS = {"baseline", "round1", "specimen", "attempts", "status", "extraction"}


def build_summary(round_dir: Path, repo: Path, baseline_rev: str, round1_rev: str,
                  round1_agent_prefix: str, label: str = "round2",
                  prior_rounds: tuple[tuple[str, str, str], ...] = ()) -> dict:
    """`label` names this round's counts; `prior_rounds` adds comparisons
    against earlier rounds' evidence directories as (label, rev, repo-relative
    round dir), reading `<dir>/artifacts/<specimen>/coverage.json` at rev."""
    labels = [label, *(p[0] for p in prior_rounds)]
    for lbl in labels:
        # Labels become row keys next to the fixed ones (and `<label>_status`),
        # so they are lowercase alphanumerics outside the reserved set.
        if not re.fullmatch(r"[a-z][a-z0-9]*", lbl) or lbl in RESERVED_ROW_LABELS:
            raise SystemExit(f"round label {lbl!r} collides with a summary key; use e.g. round3")
    if len(set(labels)) != len(labels):
        raise SystemExit(f"round labels {labels} collide with each other")
    run_doc = json.loads((round_dir / "run.json").read_text(encoding="utf-8"))
    baseline_rev, round1_rev = resolve_commit(repo, baseline_rev), resolve_commit(repo, round1_rev)
    prior_rounds = tuple((lbl, resolve_commit(repo, rev), d.strip("/")) for lbl, rev, d in prior_rounds)
    for lbl, rev, d in prior_rounds:
        if git_blob(repo, rev, f"{d}/run.json") is None:
            raise SystemExit(f"--prior-round {lbl}: {d}/run.json is not in {rev}; not a round evidence directory")
    rows, inputs = [], []
    for rel in run_doc["protocol"]["specimens"]:
        attempts = load_attempts(round_dir / "invocations" / rel / "attempts.jsonl")
        success = [a for a in attempts if a["outcome"] == "success"]
        if len(success) > 1:
            raise SystemExit(f"{rel}: more than one successful invocation recorded; protocol violated")
        if success and attempts[-1]["outcome"] != "success":
            raise SystemExit(f"{rel}: invocation recorded after a success; protocol violated")
        row: dict = {"specimen": rel, "attempts": len(attempts),
                     "failure_signatures": sorted({a["failure_signature"] for a in attempts
                                                   if a["outcome"] == "failed"}),
                     "prior_not_measured": rel in PRIOR_NOT_MEASURED}
        art = round_dir / "artifacts" / rel
        if success:
            row["status"] = "measured"
            row["success_attempt"] = success[0]["attempt"]
            row[label] = coverage_counts(json.loads((art / "coverage.json").read_text(encoding="utf-8")))
            row["extraction"] = extraction_profile(json.loads((art / "audit.json").read_text(encoding="utf-8")))
            fixed_audit = art / "fixed" / "audit.json"
            if fixed_audit.is_file():
                row["extraction_fixed"] = extraction_profile(json.loads(fixed_audit.read_text(encoding="utf-8")))
        else:
            row["status"] = "not_measured" if len(attempts) >= run_doc["protocol"]["max_attempts"] else "incomplete"
        for cmp_label, rev in (("baseline", baseline_rev), ("round1", round1_rev)):
            rel_cov = f"{rel}/{WITH_LLM.as_posix()}/coverage.json"
            got = git_blob(repo, rev, rel_cov)
            if got is None:
                row[cmp_label] = None
                if cmp_label == "round1":
                    row["round1_status"] = "absent"
                continue
            blob, data = got
            cov = json.loads(data)
            inputs.append({"label": cmp_label, "rev": rev, "path": rel_cov, "git_blob": blob,
                           "sha256": sha256_bytes(data), "bytes": len(data)})
            agent = (cov.get("meta") or {}).get("mumei_agent_commit") or ""
            if cmp_label == "round1" and not agent.startswith(round1_agent_prefix):
                row[cmp_label] = None
                row["round1_status"] = "not_measured"
                continue
            row[cmp_label] = coverage_counts(cov)
            if cmp_label == "round1":
                row["round1_status"] = "measured"
        for cmp_label, rev, prior_dir in prior_rounds:
            # A prior round vendors artifacts only for its measured specimens.
            rel_cov = f"{prior_dir}/artifacts/{rel}/coverage.json"
            got = git_blob(repo, rev, rel_cov)
            row[f"{cmp_label}_status"] = "measured" if got else "not_measured"
            row[cmp_label] = None
            if got:
                blob, data = got
                inputs.append({"label": cmp_label, "rev": rev, "path": rel_cov, "git_blob": blob,
                               "sha256": sha256_bytes(data), "bytes": len(data)})
                row[cmp_label] = coverage_counts(json.loads(data))
        rows.append(row)
    for rel in PRIOR_NOT_MEASURED:
        r = next((r for r in rows if r["specimen"] == rel), None)
        if r is not None and r.get("round1_status") == "measured":
            raise SystemExit(f"{rel}: pre-registered prior not_measured specimen has round-1 coverage")
    measured = lambda r: r["status"] == "measured"  # noqa: E731
    cohorts = {
        f"{label}_vs_{cmp}_symmetric": sum_cohort(
            rows, label, cmp, lambda r, cmp=cmp: measured(r) and r[cmp] is not None)
        for cmp in ("baseline", "round1", *(p[0] for p in prior_rounds))
    }
    cohorts["prior_not_measured_vs_baseline"] = sum_cohort(
        rows, label, "baseline",
        lambda r: measured(r) and r["prior_not_measured"] and r["baseline"] is not None)
    corpus = [r for r in rows if measured(r)]
    return {
        "schema": "mumei-demo/lane-c-round-summary/v1",
        "baseline_rev": baseline_rev,
        "round1_rev": round1_rev,
        "round1_agent_commit_prefix": round1_agent_prefix,
        "round_label": label,
        "prior_rounds": [{"label": lbl, "rev": rev, "round_dir": d} for lbl, rev, d in prior_rounds],
        "pins": run_doc["pins"],
        "protocol": run_doc["protocol"],
        "status_counts": {s: sum(1 for r in rows if r["status"] == s)
                          for s in ("measured", "not_measured", "incomplete")},
        "attempts_total": sum(r["attempts"] for r in rows),
        f"{label}_corpus": {"specimens": len(corpus),
                            "detected": sum(r[label]["detected"] for r in corpus),
                            "total": sum(r[label]["total"] for r in corpus)},
        "cohorts": cohorts,
        "rows": rows,
        "inputs": inputs,
    }


def write_manifest(round_dir: Path) -> Path:
    lines = []
    for p in sorted(round_dir.rglob("*")):
        if p.is_file() and p.name != MANIFEST_NAME:
            data = p.read_bytes()
            lines.append(f"{sha256_bytes(data)}  {len(data)}  {p.relative_to(round_dir).as_posix()}")
    out = round_dir / MANIFEST_NAME
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def parse_prior_round(spec: str) -> tuple[str, str, str]:
    label, sep1, rest = spec.partition("=")
    rev, sep2, round_dir = rest.partition(":")
    if not (sep1 and sep2 and label and rev and round_dir):
        raise SystemExit(f"--prior-round {spec!r}: expected LABEL=REV:ROUND_DIR")
    return label, rev, round_dir


def cmd_summarize(args: argparse.Namespace) -> int:
    round_dir = Path(args.round_dir).resolve()
    summary = build_summary(round_dir, REPO_ROOT, args.baseline_rev, args.round1_rev,
                            args.round1_agent_prefix, label=args.round_label,
                            prior_rounds=tuple(parse_prior_round(p) for p in args.prior_round))
    (round_dir / "summary.json").write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n",
                                            encoding="utf-8")
    manifest = write_manifest(round_dir)
    print(json.dumps({"status_counts": summary["status_counts"], "cohorts": summary["cohorts"]},
                     indent=2, sort_keys=True))
    print(f"manifest sha256: {sha256_bytes(manifest.read_bytes())}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("specimens", nargs="*", help="run: specimen paths relative to the worktree (default: all)")
    parser.add_argument("--round-dir", required=True, help="round evidence directory")
    parser.add_argument("--summarize", action="store_true",
                        help="derive per-specimen rows, symmetric cohorts and the manifest instead of running")
    parser.add_argument("--worktree", default=None, help="run: scratch checkout of this repo at the pinned commit")
    parser.add_argument("--mumei-agent-repo", default=None)
    parser.add_argument("--mumei-repo", default=None)
    parser.add_argument("--mumei-bin", default=None)
    parser.add_argument("--max-attempts", type=int, default=DEFAULT_MAX_ATTEMPTS)
    parser.add_argument("--jobs", type=int, default=DEFAULT_JOBS)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="per-audit timeout passed to the runner")
    parser.add_argument("--invocation-timeout", type=int, default=4 * DEFAULT_TIMEOUT + 300)
    parser.add_argument("--llm-temperature", type=float, default=None,
                        help="run: sampling temperature set as LLM_TEMPERATURE for every audit "
                             "(default: unset, provider default)")
    parser.set_defaults(llm_provenance=None)
    provenance = parser.add_mutually_exclusive_group()
    provenance.add_argument("--llm-provenance", dest="llm_provenance", action="store_true",
                            help="run: capture mumei-agent LLM provenance sidecars (default for new rounds)")
    provenance.add_argument("--no-llm-provenance", dest="llm_provenance", action="store_false",
                            help="run: explicitly omit provenance capture; recorded in the round protocol")
    parser.add_argument("--llm-provenance-schema-version", type=int, choices=[1, 2], default=None,
                        help="run: provenance capture schema version (default: 1; version 2 records "
                             "request-ID capture-state/source attribution)")
    parser.add_argument("--round-label", default="round2", help="summarize: key for this round's counts")
    parser.add_argument("--prior-round", action="append", default=[], metavar="LABEL=REV:ROUND_DIR",
                        help="summarize: also compare with an earlier round's evidence directory at REV")
    parser.add_argument("--baseline-rev", default=None, help="summarize: git revision of the baseline artifacts")
    parser.add_argument("--round1-rev", default=None, help="summarize: git revision of the previous round")
    parser.add_argument("--round1-agent-prefix", default=None,
                        help="summarize: mumei-agent commit prefix that marks a previous-round measurement")
    return parser


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.summarize:
        missing = [f for f in ("baseline_rev", "round1_rev", "round1_agent_prefix") if not getattr(args, f)]
        if missing or args.specimens:
            parser.error("--summarize needs --baseline-rev, --round1-rev, --round1-agent-prefix and no specimens")
        if args.llm_provenance_schema_version is not None:
            parser.error("--llm-provenance-schema-version only applies to a run")
        return cmd_summarize(args)
    if not args.worktree:
        parser.error("--worktree is required unless --summarize")
    args.mumei_agent_repo = args.mumei_agent_repo or str(REPO_ROOT.parent / "mumei-agent")
    args.mumei_repo = args.mumei_repo or str(REPO_ROOT.parent / "mumei")
    return cmd_run(args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
