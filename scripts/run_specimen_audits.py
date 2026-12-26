#!/usr/bin/env python3
"""Run `mumei-agent audit` over every specimen and score it against DEFECTS.json.

For each specimen directory (specimens/<language>/<id>/) this writes:

  audit/audit.json     directory audit result (--format json)
  audit/audit.md       the same audit rendered with --format markdown
  audit/coverage.json  each planted defect mapped to the audit findings

and specimens/AUDIT_SUMMARY.md (AUDIT_SUMMARY_WITH_LLM.md for a with-LLM run) with the aggregate.

Only git-tracked files are audited: they are copied to a scratch directory
first, so build output (target/, out/, node_modules/) never leaks into the
audit. Absolute scratch paths are rewritten to repo-relative paths so the
committed reports are reproducible.

Matching is deliberately simple and is documented in AUDIT_SUMMARY.md:
a finding matches a defect when it belongs to the defect's file and names the
defect's function. It counts as `detected` when the finding text also carries
a keyword for the defect's category, `function_flagged` when it names the
function but describes something else, and `missed` otherwise.

Every finding is also classified for precision: `defect_evidence` when it is
the category evidence for a planted defect, otherwise the verdict of a
reviewed ruling in scoreboard/adjudications.json (`real` or
`false_positive`), or `unreviewed`.

`--rescore` re-scores the committed audit/audit.json files without running
any audit, so a ruling change does not need a new audit run.
"""
from __future__ import annotations

import argparse
import codecs
import datetime as dt
import hashlib
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SPECIMENS_ROOT = REPO_ROOT / "specimens"
GITHUB_BLOB_BASE = "https://github.com/mumei-lang/mumei-demo/blob/main"


def github_blob_url(path: str, anchor: str | None = None) -> str:
    url = f"{GITHUB_BLOB_BASE}/{path.lstrip('/')}"
    return f"{url}#{anchor}" if anchor else url


# Categories the executable contract benchmark ports today. This stays narrower
# than the audit target set: direct static findings such as hardcoded secrets do
# not require a function port.
CONTRACT_BENCH_TARGET_CATEGORIES = {
    "integer-overflow",
    "integer-underflow",
    "division-by-zero",
    "out-of-bounds",
    "off-by-one",
    "null-dereference",
    "missing-precondition",
    "invariant-violation",
    "invalid-state-transition",
    "reentrancy",
    "access-control",
    "tx-origin-auth",
    "unchecked-call",
}

# Categories the audit pipeline targets today (see specimens/README.md).
TARGET_CATEGORIES = CONTRACT_BENCH_TARGET_CATEGORIES | {
    "hardcoded-secret",
    "insecure-randomness",
    "timing-side-channel",
}

CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "integer-overflow": ["overflow", "wrap", "arithmetic bounds"],
    "integer-underflow": ["underflow", "overflow", "wrap", "negative", "arithmetic bounds"],
    "division-by-zero": ["division", "divide", "divisor", "zero"],
    "out-of-bounds": ["bounds", "index", "out of range", "len_"],
    "off-by-one": ["bounds", "index", "off-by-one", "len_"],
    "null-dereference": ["null", "nil", "none", "undefined", "dereference"],
    "missing-precondition": ["precondition", "requires", "negative", "non-negative", "positive", "bounds contract", "range contract"],
    "invariant-violation": ["invariant", "conserv", "non-negative", "ensures"],
    "invalid-state-transition": ["transition", "invalidprestate", "pre-state"],
    "reentrancy": ["reentran", "checks-effects", "cei", "external call before"],
    "access-control": ["access control", "access-control", "onlyowner", "owner", "authoriz", "msg.sender"],
    "missing-authorization": ["authoriz", "access control", "access-control", "owner", "msg.sender"],
    "missing-authentication": ["authenticat", "credential"],
    "tx-origin-auth": ["tx.origin"],
    "unchecked-call": ["unchecked", "return value", "low-level call", "low-level value call", "erc20-like token transfer"],
    "rounding-error": ["round", "precision", "truncat"],
    "float-money": ["float", "precision", "round"],
    "sql-injection": ["sql", "inject"],
    "command-injection": ["command", "shell", "inject"],
    "path-traversal": ["traversal", "../"],
    "xss": ["xss", "escape", "html"],
    "ssrf": ["ssrf", "request forgery"],
    "open-redirect": ["redirect"],
    "insecure-deserialization": ["deserializ", "pickle"],
    "idor": ["authoriz", "idor", "owner"],
    "hardcoded-secret": ["secret", "hardcoded", "credential"],
    "weak-crypto": ["md5", "sha1", "crypto", "hash"],
    "insecure-randomness": ["random", "predictable", "credential material from a timestamp"],
    "timing-side-channel": ["timing", "constant-time", "constant time"],
    "redos": ["regex", "redos", "backtrack"],
    "race-condition": ["data race", "race condition", "mutex", "concurren", "atomic", "lost update"],
    "toctou": ["race condition", "toctou", "time-of-check"],
    "resource-leak": ["leak", "close", "resource"],
    "unbounded-resource": ["unbounded", "memory", "limit"],
    "denial-of-service": ["denial", "denial of service", "denial-of-service", "gas", "unbounded"],
    "front-running": ["front-run", "frontrun", "ordering"],
    "timestamp-dependence": ["timestamp", "block.timestamp"],
    "signature-replay": ["replay", "nonce", "signature"],
    "mass-assignment": ["mass assignment", "overwrite"],
    "information-exposure": ["exposure", "leak", "disclos"],
    "error-handling": ["exception", "unwrap", "panic", "ignored error", "unchecked error"],
    "logic-error": [],
}

STRONG_KINDS = ("verification_violations", "spec_health_issues", "cross_validation_gaps", "trusted_atoms")
CODE_EVIDENCE_KINDS = {"verification_violations"}
NON_CODE_KIND_LABELS = {
    "cross_validation_gaps": ("cross-validation spec diagnostic", "cross-validation spec diagnostics"),
    "spec_health_issues": ("spec health issue", "spec health issues"),
    "trusted_atoms": ("trusted atom advisory", "trusted atom advisories"),
}

# Verdicts a reviewer can give a finding that is not category evidence for a
# planted defect: `real` points at a real problem (a planted defect it was not
# keyword-matched to, or an issue the ground truth does not list);
# `false_positive` does not.
FINDING_VERDICTS = ("real", "false_positive")
FINDING_STATUSES = ("defect_evidence",) + FINDING_VERDICTS + ("unreviewed",)
HISTORY_SCHEMA = 2
PROVENANCE_VERSION = 2
FIXED_PATCH = "fixed.patch"
DEFECT_CATALOG = "DEFECTS.json"


def short_name(function: str) -> str:
    return re.split(r"\.|::", function)[-1]


def names_function(text: str, function: str) -> bool:
    name = re.escape(short_name(function))
    return re.search(rf"(?<![A-Za-z0-9_]){name}(?![A-Za-z0-9_])", text) is not None


def hardcoded_secret_bindings(anchor: str) -> list[str]:
    bindings = []
    assignment = re.match(
        r"^\s*(?:pub\s+)?(?:const\s+|let\s+|var\s+)?(?:mut\s+)?([A-Za-z_$][A-Za-z0-9_$]*)\s*=",
        anchor,
    )
    if assignment:
        bindings.append(assignment.group(1))
    for name in re.findall(r"(?<![A-Za-z0-9_$])[A-Za-z_$][A-Za-z0-9_$]*(?![A-Za-z0-9_$])", anchor):
        lowered = name.lower()
        credential_like = any(word in lowered for word in ("token", "secret", "password", "passwd", "credential", "apikey"))
        compound = "_" in name or any(a.islower() and b.isupper() for a, b in zip(name, name[1:]))
        if credential_like and compound and name not in bindings:
            bindings.append(name)
    return bindings


def names_defect(text: str, defect: dict) -> bool:
    if defect.get("category") == "hardcoded-secret":
        bindings = hardcoded_secret_bindings(defect.get("anchor") or "")
        return any(names_function(text, binding) for binding in bindings)
    return names_function(text, defect["function"])


def category_hit(text: str, category: str) -> bool:
    lowered = text.lower()
    return any(k in lowered for k in CATEGORY_KEYWORDS.get(category, []))


def rewrite_paths(value: Any, scratch: str, label: str) -> Any:
    if isinstance(value, str):
        return value.replace(scratch, label)
    if isinstance(value, list):
        return [rewrite_paths(v, scratch, label) for v in value]
    if isinstance(value, dict):
        return {k: rewrite_paths(v, scratch, label) for k, v in value.items()}
    return value


def git_rev(path: Path) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        return None
    return out.stdout.strip()


# Benchmark outputs kept next to each specimen; never part of its sources.
OUTPUT_DIRS = ("audit", "baselines", "llm_only")


def tracked_files(specimen_dir: Path) -> list[Path]:
    rel = specimen_dir.relative_to(REPO_ROOT)
    out = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "-z", "--", str(rel)],
        capture_output=True, text=True, check=True,
    )
    files = [REPO_ROOT / p for p in out.stdout.split("\0") if p]
    return [f for f in files if f.relative_to(specimen_dir).parts[0] not in OUTPUT_DIRS]


def audit_files(specimen_dir: Path) -> list[Path]:
    """Tracked specimen files copied into the raw-tool scratch input.

    fixed.patch is applied separately for fixed variants. DEFECTS.json is the
    scoring catalog, not code input, and is never copied to the tools."""
    excluded = {FIXED_PATCH, DEFECT_CATALOG}
    return [f for f in tracked_files(specimen_dir)
            if f.relative_to(specimen_dir).as_posix() not in excluded]


def apply_fixed_patch(patch: Path, scratch: Path) -> None:
    """Apply a specimen's fixed.patch to a scratch copy (paths relative to the specimen)."""
    proc = subprocess.run(["git", "apply", "--whitespace=nowarn", str(patch.resolve())],
                          cwd=scratch, capture_output=True, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"{patch}: does not apply: {proc.stderr.strip()}")


def audit_command_description(llm_provenance: bool = False, llm_provenance_schema_version: int = 1) -> str:
    if llm_provenance:
        llm_provenance_schema_version = validate_llm_provenance_schema_version(llm_provenance_schema_version)
        command = AUDIT_COMMAND + " --llm-provenance-output <invocation-sidecar-jsonl>"
        if llm_provenance_schema_version != 1:
            command += f" --llm-provenance-schema-version {llm_provenance_schema_version}"
        return command
    return AUDIT_COMMAND


def run_audit(agent_repo: Path, mumei_bin: str, target: Path, fmt: str, timeout: int,
              allow_llm: bool = False, provenance_output: Path | None = None,
              provenance_schema_version: int = 1) -> tuple[int, str, str]:
    env = dict(os.environ, MUMEI_BIN=mumei_bin)
    if not allow_llm:
        # Machinery-level enforcement of the corpus rule "don't run LLM audits
        # unasked": an empty value still counts as set for python-dotenv (which
        # never overrides existing variables), so the agent repo's .env cannot
        # re-enable a provider either; `llm_configured` treats empty as absent.
        env["LLM_API_KEY"] = ""
        env["OPENAI_API_KEY"] = ""
    cmd = [
        "uv", "run", "python", "-m", "agent", "audit",
        "--code-file", str(target), "--format", fmt, "--fail-on", "never",
    ]
    if provenance_output is not None:
        provenance_schema_version = validate_llm_provenance_schema_version(provenance_schema_version)
        cmd.extend(["--llm-provenance-output", str(provenance_output)])
        if provenance_schema_version != 1:
            cmd.extend(["--llm-provenance-schema-version", str(provenance_schema_version)])
    proc = subprocess.run(cmd, cwd=agent_repo, env=env, capture_output=True, text=True, timeout=timeout)
    return proc.returncode, proc.stdout, proc.stderr


LLM_PROVENANCE_BINDING_SCHEMA_V0 = "mumei-demo.lane-c-llm-provenance-binding/v0"
LLM_PROVENANCE_BINDING_SCHEMA_V1 = "mumei-demo.lane-c-llm-provenance-binding/v1"
LLM_PROVENANCE_CAPTURE_SCHEMA_V1 = "mumei-agent.llm-provenance/v1"
LLM_PROVENANCE_CAPTURE_SCHEMA_V2 = "mumei-agent.llm-provenance/v2"
LLM_PROVENANCE_CAPTURE_SCHEMAS = (LLM_PROVENANCE_CAPTURE_SCHEMA_V1, LLM_PROVENANCE_CAPTURE_SCHEMA_V2)
LLM_PROVENANCE_V2_CAPTURE_STATES = ("unobserved", "absent", "unambiguous", "conflict", "invalid")
LLM_PROVENANCE_V2_CAPTURE_SOURCES = ("response_header", "sdk_fallback", "none")
LLM_PROVENANCE_V2_HEADER_NAME_SETS = (
    [],
    ["x-request-id"],
    ["request-id"],
    ["x-request-id", "request-id"],
)
LLM_PROVENANCE_V2_CAPTURE_KEYS = {"request_id_capture_state", "request_id_source", "request_id_header_names"}
LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION = {
    1: LLM_PROVENANCE_CAPTURE_SCHEMA_V1,
    2: LLM_PROVENANCE_CAPTURE_SCHEMA_V2,
}
LLM_PROVENANCE_BINDING_SCHEMA_BY_CAPTURE_SCHEMA = {
    LLM_PROVENANCE_CAPTURE_SCHEMA_V1: LLM_PROVENANCE_BINDING_SCHEMA_V0,
    LLM_PROVENANCE_CAPTURE_SCHEMA_V2: LLM_PROVENANCE_BINDING_SCHEMA_V1,
}
LLM_PROVENANCE_CAPTURE_SCHEMA_BY_BINDING_SCHEMA = {
    binding: capture for capture, binding in LLM_PROVENANCE_BINDING_SCHEMA_BY_CAPTURE_SCHEMA.items()
}
# Backward-compatible names for the original v1-capture/v0-binding pair.
LLM_PROVENANCE_BINDING_SCHEMA = LLM_PROVENANCE_BINDING_SCHEMA_V0
LLM_PROVENANCE_CAPTURE_SCHEMA = LLM_PROVENANCE_CAPTURE_SCHEMA_V1
LLM_PROVENANCE_EVIDENCE_BOUNDARY = "operational provenance only; not correctness, defect absence, finding truth or falsity, approval, adequacy, semantic-equivalence, or production-acceptance evidence"
LLM_PROVENANCE_JSON_SIDECAR = "llm-provenance.jsonl"
LLM_PROVENANCE_MARKDOWN_SIDECAR = "llm-provenance.markdown.jsonl"


def validate_llm_provenance_schema_version(schema_version: object) -> int:
    if type(schema_version) is not int or schema_version not in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION:
        raise ValueError(f"unsupported LLM provenance schema version: {schema_version!r}")
    return schema_version


def llm_provenance_schema_version_for_capture_schema(capture_schema: object) -> int | None:
    for version, schema in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION.items():
        if capture_schema == schema:
            return version
    return None


def load_llm_provenance_validator(agent_repo: Path):
    """Load mumei-agent's sidecar validator without importing the audit package."""
    path = agent_repo / "agent" / "llm_provenance.py"
    spec = importlib.util.spec_from_file_location("mumei_agent_llm_provenance", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise SystemExit(f"{agent_repo}: mumei-agent LLM provenance validator is unavailable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    validate = getattr(module, "validate_jsonl_bytes", None)
    if not callable(validate):
        raise SystemExit(f"{path}: validate_jsonl_bytes is unavailable")
    return validate


def _object_without_duplicate_keys(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite_json_constant(value: str) -> object:
    raise ValueError(f"non-finite JSON constant {value!r}")


def strict_json_loads(text: str) -> object:
    return json.loads(text, object_pairs_hook=_object_without_duplicate_keys,
                      parse_constant=_reject_nonfinite_json_constant)


def _light_validate_v2_capture_metadata(event: dict, index: int) -> list[str]:
    problems = []
    missing = sorted((LLM_PROVENANCE_V2_CAPTURE_KEYS | {"request_id"}) - set(event))
    if missing:
        return [f"event {index}: missing v2 capture metadata {', '.join(missing)}"]
    state = event.get("request_id_capture_state")
    source = event.get("request_id_source")
    names = event.get("request_id_header_names")
    request_id = event.get("request_id")
    if state not in LLM_PROVENANCE_V2_CAPTURE_STATES:
        problems.append(f"event {index}: invalid v2 capture state")
    if source not in LLM_PROVENANCE_V2_CAPTURE_SOURCES:
        problems.append(f"event {index}: invalid v2 capture source")
    if not isinstance(names, list) or names not in LLM_PROVENANCE_V2_HEADER_NAME_SETS:
        problems.append(f"event {index}: invalid v2 capture header names")
        names = []
    if problems:
        return problems
    if state in ("unobserved", "absent") and names:
        problems.append(f"event {index}: absent or unobserved capture state carries header names")
    if state == "conflict" and names != ["x-request-id", "request-id"]:
        problems.append(f"event {index}: conflict capture state must carry both header names")
    if state in ("unambiguous", "invalid") and not names:
        problems.append(f"event {index}: capture state requires at least one header name")
    if state == "unambiguous":
        if source != "response_header" or request_id is None:
            problems.append(f"event {index}: unambiguous capture state contradicts request_id source/value")
    elif source == "response_header":
        problems.append(f"event {index}: response_header source requires unambiguous capture state")
    if state in ("conflict", "invalid") and (source != "none" or request_id is not None):
        problems.append(f"event {index}: conflict or invalid capture state must fail closed to null")
    if state == "absent" and source == "sdk_fallback":
        problems.append(f"event {index}: sdk_fallback source requires unobserved capture state")
    if state == "unobserved" and source == "sdk_fallback" and request_id is None:
        problems.append(f"event {index}: sdk_fallback source without request_id")
    if source == "none" and request_id is not None:
        problems.append(f"event {index}: request_id present despite none source")
    return problems


def light_validate_llm_provenance_sidecar(path: Path) -> list[str]:
    """Structural cross-check; mumei-agent's validator remains authoritative."""
    try:
        rows = [strict_json_loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    except (OSError, UnicodeDecodeError, ValueError):
        return ["malformed JSONL"]
    if len(rows) < 2:
        return ["missing run_start/run_end"]
    if any(not isinstance(row, dict) for row in rows):
        return ["non-object row"]
    capture_schema = rows[0].get("schema")
    if capture_schema not in LLM_PROVENANCE_CAPTURE_SCHEMAS or rows[0].get("record_type") != "run_start":
        return ["invalid run_start"]
    if rows[-1].get("schema") != capture_schema or rows[-1].get("record_type") != "run_end":
        return ["invalid run_end"]
    events = rows[1:-1]
    problems = []
    run_id = rows[0].get("run_id")
    event_count = rows[-1].get("event_count")
    if not isinstance(run_id, str) or not run_id:
        problems.append("run_start run_id is not a non-empty string")
    if type(event_count) is not int:
        problems.append("run_end event_count is not an integer")
    if rows[-1].get("run_id") != run_id or event_count != len(events):
        problems.append("run boundary mismatch")
    for index, event in enumerate(events, 1):
        if event.get("schema") != capture_schema or event.get("record_type") != "event":
            problems.append(f"event {index}: invalid row type")
        elif event.get("run_id") != run_id or type(event.get("sequence")) is not int or event.get("sequence") != index:
            problems.append(f"event {index}: run/sequence mismatch")
        if capture_schema == LLM_PROVENANCE_CAPTURE_SCHEMA_V2:
            problems.extend(_light_validate_v2_capture_metadata(event, index))
        elif LLM_PROVENANCE_V2_CAPTURE_KEYS & set(event):
            problems.append(f"event {index}: v1 event carries v2 capture metadata")
    return problems


def validate_llm_provenance_sidecar(path: Path, agent_repo: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"{path}: LLM provenance sidecar was not written")
    problems = load_llm_provenance_validator(agent_repo)(path.read_bytes())
    if problems:
        raise SystemExit(f"{path}: invalid LLM provenance sidecar: {'; '.join(problems[:3])}")


def llm_provenance_sidecar_specs(out_dir: Path) -> list[tuple[str, Path, str]]:
    specs = [
        ("audit.json", out_dir / LLM_PROVENANCE_JSON_SIDECAR, LLM_PROVENANCE_JSON_SIDECAR),
        ("audit.md", out_dir / LLM_PROVENANCE_MARKDOWN_SIDECAR, LLM_PROVENANCE_MARKDOWN_SIDECAR),
    ]
    fixed_dir = out_dir / "fixed"
    if (fixed_dir / "audit.json").is_file():
        specs.extend([
            ("fixed/audit.json", fixed_dir / LLM_PROVENANCE_JSON_SIDECAR,
             f"fixed/{LLM_PROVENANCE_JSON_SIDECAR}"),
            ("fixed/audit.md", fixed_dir / LLM_PROVENANCE_MARKDOWN_SIDECAR,
             f"fixed/{LLM_PROVENANCE_MARKDOWN_SIDECAR}"),
        ])
    return specs


def _provenance_rows_or_none(path: Path) -> list[object] | None:
    try:
        return [strict_json_loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    except (OSError, UnicodeDecodeError, ValueError):
        return None


def llm_provenance_call_consistency_problems(sidecar_path: Path, audit_json_path: Path) -> list[str]:
    """Lower-bound consistency between a JSON audit report and its capture sidecar.

    `llm_usage.calls` counts only responses carrying provider usage data, so exact
    equality with capture events is not a valid completeness proof. When that
    count is positive, however, a capture with fewer events or no successful event
    is necessarily incomplete for the central audit path.
    """
    try:
        audit = strict_json_loads(audit_json_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError):
        return ["corresponding audit report unavailable or malformed"]
    if not isinstance(audit, dict):
        return ["corresponding audit report is not an object"]
    usage = audit.get("llm_usage")
    if usage is None:
        return []
    calls = usage.get("calls") if isinstance(usage, dict) else None
    if type(calls) is not int or calls < 0:
        return ["corresponding audit report has invalid llm_usage.calls"]
    if calls == 0:
        return []
    rows = _provenance_rows_or_none(sidecar_path)
    if rows is None or len(rows) < 2 or any(not isinstance(row, dict) for row in rows):
        return []
    event_count = rows[-1].get("event_count")
    if type(event_count) is not int or event_count < calls:
        return [f"capture count below usage-reporting LLM calls ({event_count} < {calls})"]
    events = rows[1:-1]
    if not any(event.get("status") == "success" for event in events):
        return ["no successful captured LLM event despite usage-reporting audit calls"]
    return []


def provenance_sidecar_entry(path: Path, output: str, relative: str) -> dict:
    data = path.read_bytes()
    rows = [strict_json_loads(line) for line in data.decode("utf-8").splitlines()]
    return {
        "output": output,
        "path": relative,
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
        "run_id": rows[0]["run_id"],
        "event_count": rows[-1]["event_count"],
    }


def collect_llm_provenance_binding(out_dir: Path) -> dict:
    """Digest-bind every provenance sidecar belonging to one audit output root.

    This is operational chain-of-custody metadata only. It never promotes LLM
    hypotheses or provenance identifiers to correctness/approval evidence.
    """
    specs = llm_provenance_sidecar_specs(out_dir)
    artifacts = []
    missing = []
    for output, path, relative in specs:
        if not path.is_file():
            missing.append(relative)
            continue
        shape_problems = light_validate_llm_provenance_sidecar(path)
        if shape_problems:
            raise SystemExit(f"{path}: structurally invalid LLM provenance sidecar: "
                             f"{'; '.join(shape_problems[:3])}")
        if output.endswith("audit.json"):
            consistency = llm_provenance_call_consistency_problems(path, out_dir / output)
            if consistency:
                raise SystemExit(f"{path}: inconsistent LLM provenance capture: "
                                 f"{'; '.join(consistency[:3])}")
        artifacts.append(provenance_sidecar_entry(path, output, relative))
    if missing:
        raise SystemExit(f"{out_dir}: missing LLM provenance sidecar(s): {', '.join(missing)}")
    capture_schemas = set()
    for _, path, _ in specs:
        rows = _provenance_rows_or_none(path)
        if rows is not None and rows and isinstance(rows[0], dict):
            capture_schemas.add(rows[0].get("schema"))
    if len(capture_schemas) != 1:
        raise SystemExit(f"{out_dir}: mixed LLM provenance capture schemas: {sorted(map(str, capture_schemas))}")
    capture_schema = next(iter(capture_schemas))
    binding_schema = LLM_PROVENANCE_BINDING_SCHEMA_BY_CAPTURE_SCHEMA.get(capture_schema)
    if binding_schema is None:
        raise SystemExit(f"{out_dir}: unsupported LLM provenance capture schema {capture_schema!r}")
    return {
        "schema": binding_schema,
        "capture_schema": capture_schema,
        "evidence_boundary": LLM_PROVENANCE_EVIDENCE_BOUNDARY,
        "artifacts": artifacts,
    }


def clear_llm_provenance_sidecars(out_dir: Path) -> None:
    for path in (
        out_dir / LLM_PROVENANCE_JSON_SIDECAR,
        out_dir / LLM_PROVENANCE_MARKDOWN_SIDECAR,
        out_dir / "fixed" / LLM_PROVENANCE_JSON_SIDECAR,
        out_dir / "fixed" / LLM_PROVENANCE_MARKDOWN_SIDECAR,
    ):
        if not path.exists() and not path.is_symlink():
            continue
        if not path.is_file():
            raise SystemExit(f"{path}: refusing to treat non-file provenance sidecar path as generated output")
        try:
            path.unlink()
        except OSError as exc:
            raise SystemExit(f"{path}: unable to remove stale provenance sidecar: {exc}") from exc


def collect_findings(file_result: dict) -> list[dict]:
    findings = []
    for kind in STRONG_KINDS:
        for item in file_result.get(kind) or []:
            text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False, sort_keys=True)
            findings.append({"kind": kind, "text": text})
    for cx in file_result.get("counterexample_values") or []:
        fn = cx.get("function_name", "")
        findings.append({
            "kind": "counterexample_values",
            "text": f"counterexample for `{fn}`: {json.dumps(cx.get('counterexample'), sort_keys=True)}",
        })
    return findings


def is_supporting(finding: dict) -> bool:
    """Counterexample entries back up another finding; they are not separate
    findings for matching-free buckets or precision."""
    return finding["kind"] == "counterexample_values" or "Z3 Counter-example:" in finding["text"]


def review_key(review: dict) -> tuple[str, str, str]:
    return (review["specimen"], review["file"], review["finding_contains"])


def empty_finding_counts() -> dict[str, int]:
    return {"total": 0, **{s: 0 for s in FINDING_STATUSES}}


def fixed_kind_counts(findings: list[dict]) -> dict:
    """Split fixed-variant findings by the runner's raw audit kind.

    `verification_violations` are the only findings counted as code-evidence
    false alarms, and only when no ruling marks them real. All other kinds stay
    visible under their raw kind without assigning them one shared semantic;
    they still contribute to the legacy all-kind false-alarm total when not real.
    """
    non_code_kind_counts: dict[str, int] = {}
    code_evidence_false_alarms = 0
    for finding in findings:
        kind = finding.get("kind") or "unknown"
        if kind in CODE_EVIDENCE_KINDS:
            if finding.get("status") != "real":
                code_evidence_false_alarms += 1
        else:
            non_code_kind_counts[kind] = non_code_kind_counts.get(kind, 0) + 1
    return {
        "code_evidence_false_alarms": code_evidence_false_alarms,
        "non_code_kind_counts": non_code_kind_counts,
    }


def fixed_decomposition(fixed: dict) -> dict:
    if "code_evidence_false_alarms" in fixed and "non_code_kind_counts" in fixed:
        return {
            "code_evidence_false_alarms": fixed["code_evidence_false_alarms"],
            "non_code_kind_counts": dict(fixed["non_code_kind_counts"]),
        }
    return fixed_kind_counts(fixed.get("findings") or [])


def plural(count: int, singular: str, plural_form: str | None = None) -> str:
    word = singular if count == 1 else (plural_form or singular + "s")
    return f"{count} {word}"


def non_code_kind_label(kind: str) -> tuple[str, str]:
    if kind in NON_CODE_KIND_LABELS:
        return NON_CODE_KIND_LABELS[kind]
    fallback = kind.replace("_", "-")
    return fallback, fallback + "s"


def format_non_code_kind_counts(counts: dict[str, int], empty: str = "0 non-code findings") -> str:
    parts = []
    for kind, count in sorted(counts.items()):
        if count:
            singular, plural_form = non_code_kind_label(kind)
            parts.append(plural(count, singular, plural_form))
    return ", ".join(parts) if parts else empty


def fixed_kind_breakdown(fixed: dict) -> str:
    if "code_evidence_false_alarms" not in fixed or "non_code_kind_counts" not in fixed:
        return "kind decomposition unavailable"
    return (
        plural(fixed["code_evidence_false_alarms"], "code-evidence false alarm")
        + "; "
        + format_non_code_kind_counts(fixed["non_code_kind_counts"])
    )


def classify_findings(by_file: dict[str, list[dict]], evidence: set[tuple[str, int]],
                      specimen: str | None, finding_reviews: list[dict]) -> dict:
    """Give every non-supporting finding a precision status.

    A ruling applies to a finding when specimen and file match and its
    `finding_contains` is a substring of the finding text. Category evidence
    is never overridden by a ruling (use a `not_category_evidence` defect
    ruling for that). Conflicting verdicts on one finding are an error.
    """
    reviews = [r for r in finding_reviews if r.get("specimen") == specimen]
    used: set[tuple[str, str, str]] = set()
    records = []
    for rel, findings in sorted(by_file.items()):
        for i, f in enumerate(findings):
            if is_supporting(f):
                continue
            rec = {"file": rel, "kind": f["kind"], "text": f["text"]}
            if (rel, i) in evidence:
                rec["status"] = "defect_evidence"
            else:
                hits = [r for r in reviews if r["file"] == rel and r["finding_contains"] in f["text"]]
                verdicts = {r["verdict"] for r in hits}
                if len(verdicts) > 1:
                    raise SystemExit(
                        f"{specimen}: conflicting finding reviews {sorted(verdicts)} for "
                        f"{rel}: {f['text'][:120]!r}")
                if hits:
                    rec["status"] = hits[0]["verdict"]
                    rec["reason"] = hits[0]["reason"]
                    used.update(review_key(r) for r in hits)
                else:
                    rec["status"] = "unreviewed"
            records.append(rec)
    counts_ = empty_finding_counts()
    for rec in records:
        counts_["total"] += 1
        counts_[rec["status"]] += 1
    return {"findings": records, "finding_counts": counts_,
            "reviews_used": [list(k) for k in sorted(used)]}


def findings_by_file(audit: dict, label: str) -> dict[str, list[dict]]:
    by_file: dict[str, list[dict]] = {}
    for fr in audit.get("file_results") or []:
        src = str(fr.get("source_file", ""))
        rel = src[len(label) + 1:] if src.startswith(label + "/") else src
        by_file.setdefault(rel, []).extend(collect_findings(fr))
    return by_file


def score(defects_doc: dict, audit: dict, label: str,
          adjudications: list[dict] | None = None,
          finding_reviews: list[dict] | None = None) -> dict:
    adjudications = adjudications or []
    by_file = findings_by_file(audit, label)

    matched_finding_ids: set[tuple[str, int]] = set()
    evidence_ids: set[tuple[str, int]] = set()
    results = []
    for d in defects_doc["defects"]:
        findings = by_file.get(d["file"], [])
        hits = [(i, f) for i, f in enumerate(findings) if names_defect(f["text"], d)]
        cat_hits = [(i, f) for i, f in hits if category_hit(f["text"], d["category"])]
        applied = []
        for a in adjudications:
            if a.get("defect") != d["id"] or a.get("verdict") != "not_category_evidence":
                continue
            needle = a.get("finding_contains", "")
            if not needle:
                continue
            kept = []
            for i, f in cat_hits:
                if needle in f["text"]:
                    applied.append(a.get("reason", ""))
                else:
                    kept.append((i, f))
            cat_hits = kept
        if cat_hits:
            status, used = "detected", cat_hits
            evidence_ids.update((d["file"], i) for i, _ in cat_hits)
        elif hits:
            status, used = "function_flagged", hits
        else:
            status, used = "missed", []
        for i, _ in hits:
            matched_finding_ids.add((d["file"], i))
        entry = {
            "id": d["id"],
            "file": d["file"],
            "function": d["function"],
            "category": d["category"],
            "class": d["class"],
            "in_target_category": d["category"] in TARGET_CATEGORIES,
            "status": status,
            "findings": [f["text"] for _, f in used],
        }
        if applied:
            entry["adjudicated"] = applied
        results.append(entry)

    unmatched = []
    for rel, findings in sorted(by_file.items()):
        for i, f in enumerate(findings):
            if (rel, i) not in matched_finding_ids and not is_supporting(f):
                unmatched.append({"file": rel, "kind": f["kind"], "text": f["text"]})
    classified = classify_findings(by_file, evidence_ids, defects_doc.get("specimen"),
                                   finding_reviews or [])
    return {"defects": results, "unmatched_findings": unmatched, **classified}


def score_fixed(defects_doc: dict, audit: dict, label: str,
                adjudications: list[dict] | None = None,
                finding_reviews: list[dict] | None = None) -> dict:
    """Score the audit of a specimen with its fixed.patch applied.

    Every planted defect is gone, so category evidence no longer counts as a
    hit: a defect that would still be `detected` is reported in
    `still_reported`, and its finding is a false alarm unless a ruling marks
    it `real` (an issue the patch leaves in place)."""
    scored = score(defects_doc, audit, label, adjudications)
    classified = classify_findings(findings_by_file(audit, label), set(),
                                   defects_doc.get("specimen"), finding_reviews or [])
    fc = classified["finding_counts"]
    return {
        "defects": len(defects_doc["defects"]),
        "still_reported": [d["id"] for d in scored["defects"] if d["status"] == "detected"],
        "still_function_flagged": [d["id"] for d in scored["defects"] if d["status"] == "function_flagged"],
        "false_alarms": fc["total"] - fc["real"],
        **fixed_kind_counts(classified["findings"]),
        **classified,
    }


def counts(results: list[dict]) -> dict[str, int]:
    c = {"total": len(results), "detected": 0, "function_flagged": 0, "missed": 0}
    for r in results:
        c[r["status"]] += 1
    return c


def aggregate(coverages: list[dict]) -> dict:
    """Totals, per-language and per-category stats over a set of coverages.

    Shared by write_summary and the history entry so numbers are computed once.
    """
    totals = {"total": 0, "detected": 0, "function_flagged": 0,
              "missed": 0, "target_total": 0, "target_detected": 0, "unmatched": 0}
    by_lang: dict[str, dict[str, int]] = {}
    by_cat: dict[str, dict[str, Any]] = {}
    findings = empty_finding_counts()
    fixed = {"specimens": 0, "defects": 0, "still_reported": 0, "findings": 0,
             "real": 0, "false_alarms": 0, "unreviewed": 0,
             "code_evidence_false_alarms": 0, "non_code_kind_counts": {}}
    for cov in coverages:
        for k, v in (cov.get("finding_counts") or {}).items():
            findings[k] = findings.get(k, 0) + v
        fx = cov.get("fixed")
        if fx:
            fixed["specimens"] += 1
            fixed["defects"] += fx["defects"]
            fixed["still_reported"] += len(fx["still_reported"])
            fixed["findings"] += fx["finding_counts"]["total"]
            fixed["real"] += fx["finding_counts"]["real"]
            fixed["false_alarms"] += fx["false_alarms"]
            fixed["unreviewed"] += fx["finding_counts"].get("unreviewed", 0)
            decomposed = fixed_decomposition(fx)
            fixed["code_evidence_false_alarms"] += decomposed["code_evidence_false_alarms"]
            for kind, count in decomposed["non_code_kind_counts"].items():
                fixed["non_code_kind_counts"][kind] = fixed["non_code_kind_counts"].get(kind, 0) + count
        c = cov["counts"]
        for k in ("total", "detected", "function_flagged", "missed"):
            totals[k] += c[k]
        tgt = [r for r in cov["defects"] if r["in_target_category"]]
        td = sum(1 for r in tgt if r["status"] == "detected")
        totals["target_total"] += len(tgt)
        totals["target_detected"] += td
        totals["unmatched"] += len(cov["unmatched_findings"])
        lang = by_lang.setdefault(cov["language"], {"total": 0, "detected": 0, "flagged": 0,
                                                    "target_total": 0, "target_detected": 0})
        lang["total"] += c["total"]
        lang["detected"] += c["detected"]
        lang["flagged"] += c["detected"] + c["function_flagged"]
        lang["target_total"] += len(tgt)
        lang["target_detected"] += td
        for r in cov["defects"]:
            bc = by_cat.setdefault(r["category"], {"total": 0, "detected": 0, "function_flagged": 0,
                                                   "missed": 0,
                                                   "in_target": r["category"] in TARGET_CATEGORIES})
            bc["total"] += 1
            bc[r["status"]] += 1
    return {"totals": totals, "by_language": by_lang, "by_category": by_cat,
            "findings": findings, "fixed": fixed}


def precision_range(fc: dict | None) -> tuple[float, float] | None:
    """(lower, upper) precision: unreviewed findings counted as false
    positives for the lower bound and as real for the upper bound. None when
    there is nothing to measure (no findings, or a run from before findings
    were classified)."""
    if not fc or not fc.get("total"):
        return None
    good = fc.get("defect_evidence", 0) + fc.get("real", 0)
    return good / fc["total"], (good + fc.get("unreviewed", 0)) / fc["total"]


def fmt_precision(fc: dict | None) -> str:
    rng = precision_range(fc)
    if rng is None:
        return "n/a" if fc else "—"
    lo, hi = (f"{100 * x:.0f}%" for x in rng)
    return lo if lo == hi else f"{lo}–{hi}"


def adjudication_state(unreviewed_findings: int, stale_finding_reviews: int) -> dict:
    """Machine-readable distinction between current reviewed rulings and a
    provisional runner score. Detection counts are matcher outputs in both
    cases; this state is about precision and fixed-variant alarm rulings."""
    complete = unreviewed_findings == 0 and stale_finding_reviews == 0
    return {
        "state": "complete" if complete else "incomplete",
        "unreviewed_findings": unreviewed_findings,
        "stale_finding_reviews": stale_finding_reviews,
        "review_basis": "current_reviewed_rulings" if complete else "runner_score",
    }


def aggregate_adjudication(agg: dict, stale_count: int) -> dict:
    """Adjudication readiness across buggy and fixed-variant findings."""
    unreviewed = (agg["findings"].get("unreviewed", 0)
                  + agg["fixed"].get("unreviewed", 0))
    return adjudication_state(unreviewed, stale_count)


def entry_adjudication(run: dict) -> dict:
    """Adjudication state for a history entry, keeping pre-schema runs unknown.

    Legacy entries do not record how much of the fixed-variant false-alarm count
    was unreviewed, so `--render-only` must not reconstruct or upgrade them.
    """
    return run.get("adjudication") or {
        "state": "unknown",
        "unreviewed_findings": None,
        "stale_finding_reviews": run.get("stale_finding_reviews"),
        "review_basis": "legacy_history_rescore_required",
    }


def fmt_adjudication(run: dict) -> str:
    adjudication = entry_adjudication(run)
    if adjudication["state"] == "complete":
        return "complete"
    if adjudication["state"] == "incomplete":
        return (f"incomplete ({adjudication['unreviewed_findings']} unreviewed, "
                f"{adjudication['stale_finding_reviews']} stale)")
    return "unknown — rescore"


def fmt_fixed(fx: dict | None) -> str:
    if not fx:
        return "—"
    return f"{fx['false_alarms']} / {fx['specimens']} specimens"


def current_review_usage(cov: dict, finding_reviews: list[dict]) -> set[tuple[str, str, str]]:
    """Review keys matching the findings recorded in a coverage file under the
    current rulings, ignoring stale `reviews_used` data from an older rulings file."""
    reviews = [r for r in finding_reviews if r.get("specimen") == cov["specimen"]]
    used = set()
    sections = [cov]
    if cov.get("fixed"):
        sections.append(cov["fixed"])
    for section in sections:
        if "findings" not in section:
            used.update(tuple(k) for k in section.get("reviews_used") or [])
            continue
        for rec in section.get("findings") or []:
            if rec.get("status") == "defect_evidence":
                continue
            hits = [r for r in reviews
                    if r["file"] == rec["file"] and r["finding_contains"] in rec["text"]]
            used.update(review_key(r) for r in hits)
    return used


def stale_reviews(coverages: list[dict], finding_reviews: list[dict]) -> list[dict]:
    """Rulings for a scored specimen that matched no finding in the supplied
    coverage set under the current rulings file."""
    scored = {cov["specimen"] for cov in coverages}
    used = set().union(*(current_review_usage(cov, finding_reviews) for cov in coverages)) if coverages else set()
    return [r for r in finding_reviews
            if r["specimen"] in scored and review_key(r) not in used]


def load_complementary_coverages(coverages: list[dict], llm: bool) -> list[dict]:
    """Saved coverage for the opposite LLM mode, when present.

    `finding_reviews` are shared by both modes, so staleness is a property of
    the combined review database rather than of either mode in isolation.
    """
    complementary = []
    for cov in coverages:
        specimen_dir = SPECIMENS_ROOT / cov["language"] / cov["specimen"]
        path = audit_dir(specimen_dir, not llm) / "coverage.json"
        if path.is_file():
            complementary.append(json.loads(path.read_text(encoding="utf-8")))
    return complementary


def audit_failure(rc_json: int, rc_md: int, audit: dict) -> str | None:
    """A broken audit (nonzero exit, errors, or rate-limited skips) is fatal.

    audit["success"] is False whenever issues are found, so it is NOT a
    failure signal and is deliberately not checked here.
    """
    if rc_json != 0:
        return f"audit exited {rc_json}"
    if rc_md != 0:
        return f"markdown audit exited {rc_md}"
    errors = audit.get("errors")
    if errors:
        return f"audit reported errors: {errors[:3]}"
    skipped = audit.get("skipped_rate_limited_files")
    if skipped:
        return f"audit skipped rate-limited files: {skipped}"
    return None


def _hash_files(specimen_dir: Path, files: list[Path]) -> str:
    h = hashlib.sha256()
    for f in sorted(files):
        rel = f.relative_to(specimen_dir).as_posix()
        data = f.read_bytes() if f.is_file() else b"<missing>"
        h.update(rel.encode() + b"\0" + data + b"\0")
    return h.hexdigest()


def specimen_hash(specimen_dir: Path) -> str:
    """Legacy hash of all git-tracked specimen files (audit/ and other benchmark
    outputs excluded). Kept for compatibility with pre-provenance-version-2
    artifacts; new raw-input freshness checks use specimen_input_hash."""
    return _hash_files(specimen_dir, tracked_files(specimen_dir))


def specimen_input_hash(specimen_dir: Path) -> str:
    """Hash of the raw benchmark input closure.

    This excludes the ground-truth defect catalog but includes fixed.patch
    because fixed-variant raw findings are stored in the same artifact as the
    original findings. Untracked build outputs such as Cargo.lock or bin/ do
    not count."""
    files = [f for f in tracked_files(specimen_dir)
             if f.relative_to(specimen_dir).as_posix() != DEFECT_CATALOG]
    return _hash_files(specimen_dir, files)


def defect_catalog_hash(specimen_dir: Path) -> str:
    """Hash of the ground-truth catalog used to score raw findings."""
    path = specimen_dir / DEFECT_CATALOG
    data = path.read_bytes() if path.is_file() else b"<missing>"
    return hashlib.sha256(DEFECT_CATALOG.encode() + b"\0" + data).hexdigest()


def provenance(specimen_dir: Path) -> dict:
    return {
        "provenance_version": PROVENANCE_VERSION,
        "input_hash": specimen_input_hash(specimen_dir),
        "defect_catalog_hash": defect_catalog_hash(specimen_dir),
    }


def defect_catalog_matches(record: dict, specimen_dir: Path) -> bool | None:
    """Whether scored rows match the current defect catalog.

    Legacy artifacts have no catalog hash and rely on the full-specimen hash
    check instead; None means no catalog provenance is available."""
    if record.get("defect_catalog_hash") is None:
        return None
    return record["defect_catalog_hash"] == defect_catalog_hash(specimen_dir)


def raw_input_matches(record: dict, specimen_dir: Path, legacy_hash=None) -> bool | None:
    """Whether a raw artifact matches the current raw input closure.

    Version-2 artifacts use input_hash, so defect-catalog edits do not stale
    raw evidence. Legacy artifacts only carry the full-specimen source_hash;
    they remain governed by the old conservative check. None means the legacy
    artifact has no provenance at all."""
    if record.get("input_hash") is not None:
        return record["input_hash"] == specimen_input_hash(specimen_dir)
    if record.get("source_hash") is None:
        return None
    if callable(legacy_hash):
        current_legacy = legacy_hash(specimen_dir)
    elif legacy_hash is None:
        current_legacy = specimen_hash(specimen_dir)
    else:
        current_legacy = legacy_hash
    return record["source_hash"] == current_legacy


def same_raw_input(a: dict, b: dict) -> bool:
    """Compare provenance across two artifacts, preferring version-2 hashes."""
    if a.get("input_hash") is not None and b.get("input_hash") is not None:
        return a["input_hash"] == b["input_hash"]
    return a.get("source_hash") == b.get("source_hash")


def audit_dir(specimen_dir: Path, llm: bool) -> Path:
    """Where a mode's audit output lives: audit/ without an LLM,
    audit/with-llm/ with one, so both modes stay side by side."""
    return specimen_dir / "audit" / "with-llm" if llm else specimen_dir / "audit"


def write_coverage(specimen_dir: Path, coverage: dict) -> None:
    out_dir = audit_dir(specimen_dir, entry_llm(coverage["meta"]))
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "coverage.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def build_coverage(specimen_dir: Path, defects_doc: dict, audit: dict, rc_json: int, rc_md: int,
                   meta: dict, adjudications: list[dict] | None,
                   finding_reviews: list[dict] | None, source_hash: str,
                   fixed_audit: dict | None = None) -> dict:
    """Score an audit result (and the fixed-variant audit, if any) into the
    audit/coverage.json record (not written here)."""
    label = str(specimen_dir.relative_to(REPO_ROOT))
    scored = score(defects_doc, audit, label, adjudications, finding_reviews)
    coverage = {
        "specimen": defects_doc["specimen"],
        "language": defects_doc["language"],
        "audit_exit_code": rc_json,
        "audit_markdown_exit_code": rc_md,
        "verification_status": audit.get("verification_status"),
        "files_audited": audit.get("total_files"),
        "files_with_issues": audit.get("files_with_issues"),
        "counts": counts(scored["defects"]),
        **scored,
        "source_hash": source_hash,
        **provenance(specimen_dir),
        "meta": meta,
    }
    if fixed_audit is not None:
        coverage["fixed"] = score_fixed(defects_doc, fixed_audit, label, adjudications, finding_reviews)
    return coverage


def rescore_specimen(specimen_dir: Path, adjudications: list[dict] | None,
                     finding_reviews: list[dict] | None, llm: bool = False,
                     agent_repo: Path | None = None) -> dict:
    """Re-score the committed audit/audit.json with the current rulings,
    keeping the audit's exit codes and run metadata from coverage.json.
    Refuses when the specimen changed since the audit. Nothing is written."""
    out_dir = audit_dir(specimen_dir, llm)
    try:
        audit = json.loads((out_dir / "audit.json").read_text(encoding="utf-8"))
        previous = json.loads((out_dir / "coverage.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise SystemExit(f"{specimen_dir.name}: nothing to rescore ({exc.filename} missing); "
                         "run a full audit first")
    if "meta" not in previous:
        raise SystemExit(f"{specimen_dir.name}: coverage.json has no run metadata; run a full audit first")
    if not isinstance(previous["meta"], dict):
        raise SystemExit(f"{specimen_dir.name}: coverage.json run metadata is not an object; run a full audit first")
    current = specimen_hash(specimen_dir)
    matches = raw_input_matches(previous, specimen_dir)
    if matches is None:
        print(f"warning: {specimen_dir.name}: coverage.json predates source hashes; "
              "assuming the sources match the audit", file=sys.stderr)
    elif not matches:
        raise SystemExit(f"{specimen_dir.name}: specimen changed since the audit; run a full audit first")
    defects_doc = json.loads((specimen_dir / "DEFECTS.json").read_text(encoding="utf-8"))
    fixed_audit = None
    if (specimen_dir / FIXED_PATCH).is_file():
        try:
            fixed_audit = json.loads((out_dir / "fixed" / "audit.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise SystemExit(f"{specimen_dir.name}: {FIXED_PATCH} has no "
                             f"{(out_dir / 'fixed' / 'audit.json').relative_to(specimen_dir)}; "
                             "run a full audit first")
    coverage = build_coverage(specimen_dir, defects_doc, audit,
                              previous.get("audit_exit_code", 0),
                              previous.get("audit_markdown_exit_code", 0),
                              previous["meta"], adjudications, finding_reviews, current, fixed_audit)
    provenance_capture_value = previous["meta"].get("llm_provenance_capture", False)
    if type(provenance_capture_value) is not bool:
        raise SystemExit(f"{specimen_dir.name}: LLM provenance capture metadata is not boolean; "
                         "run a full audit first")
    provenance_capture = provenance_capture_value
    has_provenance_binding = "llm_provenance" in previous
    if provenance_capture != has_provenance_binding:
        raise SystemExit(f"{specimen_dir.name}: LLM provenance capture metadata and coverage binding are inconsistent; "
                         "run a full audit first")
    if has_provenance_binding:
        previous_binding = previous["llm_provenance"]
        if not isinstance(previous_binding, dict):
            raise SystemExit(f"{specimen_dir.name}: LLM provenance binding is not an object; "
                             "run a full audit first")
        binding_capture_schema = previous_binding.get("capture_schema")
        if "llm_provenance_capture_schema" not in previous["meta"]:
            if binding_capture_schema != LLM_PROVENANCE_CAPTURE_SCHEMA_V1:
                raise SystemExit(f"{specimen_dir.name}: LLM provenance capture schema metadata is missing; "
                                 "run a full audit first")
        elif previous["meta"].get("llm_provenance_capture_schema") != binding_capture_schema:
            raise SystemExit(f"{specimen_dir.name}: LLM provenance capture schema metadata and binding are inconsistent; "
                             "run a full audit first")
        if agent_repo is not None:
            for _, sidecar_path, _ in llm_provenance_sidecar_specs(out_dir):
                validate_llm_provenance_sidecar(sidecar_path, agent_repo)
        rebound = collect_llm_provenance_binding(out_dir)
        if rebound != previous["llm_provenance"]:
            raise SystemExit(f"{specimen_dir.name}: committed LLM provenance binding does not match the sidecar bytes; "
                             "run a full audit first")
        coverage["llm_provenance"] = previous["llm_provenance"]
    return coverage


def audit_specimen(specimen_dir: Path, agent_repo: Path, mumei_bin: str, timeout: int,
                   meta: dict, adjudications: list[dict] | None = None,
                   finding_reviews: list[dict] | None = None, llm_provenance: bool = False,
                   llm_provenance_schema_version: int = 1) -> dict:
    if llm_provenance:
        validate_llm_provenance_schema_version(llm_provenance_schema_version)
    label = str(specimen_dir.relative_to(REPO_ROOT))
    defects_doc = json.loads((specimen_dir / "DEFECTS.json").read_text(encoding="utf-8"))
    files = audit_files(specimen_dir)
    if not files:
        raise SystemExit(f"{label}: no git-tracked files; commit the specimen first")
    patch = specimen_dir / FIXED_PATCH
    out_dir = audit_dir(specimen_dir, entry_llm(meta))
    allow_llm = entry_llm(meta)
    clear_llm_provenance_sidecars(out_dir)
    audit = _audit_copy(specimen_dir, files, label, agent_repo, mumei_bin, timeout,
                        out_dir, None, allow_llm, llm_provenance, llm_provenance_schema_version)
    fixed_audit = None
    if patch.is_file():
        fixed_audit = _audit_copy(specimen_dir, files, label, agent_repo, mumei_bin, timeout,
                                  out_dir / "fixed", patch, allow_llm, llm_provenance,
                                  llm_provenance_schema_version)
    coverage = build_coverage(specimen_dir, defects_doc, audit, 0, 0, meta, adjudications,
                              finding_reviews, specimen_hash(specimen_dir), fixed_audit)
    if llm_provenance:
        coverage["llm_provenance"] = collect_llm_provenance_binding(out_dir)
    write_coverage(specimen_dir, coverage)
    return coverage


def _audit_copy(specimen_dir: Path, files: list[Path], label: str, agent_repo: Path,
                mumei_bin: str, timeout: int, out_dir: Path, patch: Path | None,
                allow_llm: bool = False, llm_provenance: bool = False,
                llm_provenance_schema_version: int = 1) -> dict:
    """Audit a scratch copy of the specimen (with `patch` applied, if given),
    write audit.json/audit.md to out_dir and return the audit with scratch
    paths rewritten to the specimen label."""
    what = f"{label} (fixed)" if patch is not None else label
    with tempfile.TemporaryDirectory(prefix="specimen-audit-") as tmp:
        scratch = Path(tmp) / specimen_dir.name
        for f in files:
            dest = scratch / f.relative_to(specimen_dir)
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dest)
        if patch is not None:
            apply_fixed_patch(patch, scratch)
        scratch_str = str(scratch.resolve())
        json_provenance_tmp = Path(tmp) / LLM_PROVENANCE_JSON_SIDECAR
        markdown_provenance_tmp = Path(tmp) / LLM_PROVENANCE_MARKDOWN_SIDECAR
        provenance_kwargs = {}
        if llm_provenance:
            provenance_kwargs["provenance_output"] = json_provenance_tmp
            if llm_provenance_schema_version != 1:
                provenance_kwargs["provenance_schema_version"] = llm_provenance_schema_version
        rc_json, out_json, err_json = run_audit(
            agent_repo, mumei_bin, scratch, "json", timeout, allow_llm, **provenance_kwargs)
        if llm_provenance:
            provenance_kwargs["provenance_output"] = markdown_provenance_tmp
        rc_md, out_md, _ = run_audit(
            agent_repo, mumei_bin, scratch, "markdown", timeout, allow_llm, **provenance_kwargs)
        try:
            audit = json.loads(out_json)
        except json.JSONDecodeError:
            raise SystemExit(f"{what}: audit did not return JSON (exit {rc_json}):\n{err_json[-2000:]}")
        failure = audit_failure(rc_json, rc_md, audit)
        if failure:
            raise SystemExit(f"{what}: {failure}")
        if llm_provenance:
            validate_llm_provenance_sidecar(json_provenance_tmp, agent_repo)
            validate_llm_provenance_sidecar(markdown_provenance_tmp, agent_repo)
        audit = rewrite_paths(audit, scratch_str, label)
        out_dir.mkdir(parents=True, exist_ok=True)
        if llm_provenance:
            shutil.move(str(json_provenance_tmp), out_dir / LLM_PROVENANCE_JSON_SIDECAR)
            shutil.move(str(markdown_provenance_tmp), out_dir / LLM_PROVENANCE_MARKDOWN_SIDECAR)
        (out_dir / "audit.json").write_text(json.dumps(audit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        (out_dir / "audit.md").write_text(out_md.replace(scratch_str, label), encoding="utf-8")
        return audit


def pct(n: int, d: int) -> str:
    return f"{(100 * n / d):.0f}%" if d else "-"


# python-dotenv's quoted-value grammar (dotenv/parser.py).
_DOTENV_DOUBLE = re.compile(r'"((?:\\"|[^"])*)"')
_DOTENV_SINGLE = re.compile(r"'((?:\\'|[^'])*)'")
_DOTENV_DOUBLE_ESCAPES = re.compile(r"\\[\\'\"abfnrtv]")


def _dotenv_values(path: Path) -> dict[str, str]:
    """Minimal .env parser: KEY=VALUE lines, optional `export ` prefix,
    `#` comment lines and inline comments, surrounding single/double quotes
    stripped."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        quoted = _DOTENV_DOUBLE.match(value) or _DOTENV_SINGLE.match(value)
        if quoted:
            # Quoted: the value ends at the closing (unescaped) quote and a
            # trailing `# comment` is ignored; escapes decode as python-dotenv does.
            if value[0] == '"':
                value = _DOTENV_DOUBLE_ESCAPES.sub(
                    lambda m: codecs.decode(m.group(0), "unicode-escape"), quoted.group(1))
            else:
                value = re.sub(r"\\[\\']", lambda m: m.group(0)[-1], quoted.group(1))
        else:
            # Unquoted: whitespace followed by `#` starts a comment.
            value = re.split(r"\s+#", value, maxsplit=1)[0]
        values[key] = value
    return values


def llm_configured(agent_repo: Path) -> bool:
    """Mirror of mumei-agent's agent/config.py: the audit uses an LLM when
    `LLM_API_KEY` or `OPENAI_API_KEY` is non-empty — in os.environ, or in the
    agent repo's `.env` (which mumei-agent loads via python-dotenv)."""
    keys = ("LLM_API_KEY", "OPENAI_API_KEY")
    for key in keys:
        if os.environ.get(key):
            return True
    dotenv = _dotenv_values(agent_repo / ".env")
    return any(dotenv.get(key) for key in keys)


def _agent_setting(agent_repo: Path, name: str) -> str:
    return os.environ.get(name) or _dotenv_values(agent_repo / ".env").get(name, "")


def _agent_api_key(agent_repo: Path) -> str:
    for key in ("LLM_API_KEY", "OPENAI_API_KEY"):
        value = _agent_setting(agent_repo, key)
        if value:
            return value
    return ""


def llm_settings(agent_repo: Path) -> dict:
    """Model and endpoint host the audit's LLM calls go to, mirroring
    mumei-agent's defaults. Only the host is kept: userinfo, path and query
    of LLM_BASE_URL can carry credentials."""
    base = _agent_setting(agent_repo, "LLM_BASE_URL")
    host = urllib.parse.urlsplit(base).hostname if base else None
    return {"llm_model": _agent_setting(agent_repo, "LLM_MODEL") or "gpt-4o",
            "llm_endpoint": host or "api.openai.com"}


def openrouter_usage(agent_repo: Path, opener=urllib.request.urlopen) -> float | None:
    """Total USD spent on the configured OpenRouter key, or None when the
    endpoint is not OpenRouter or the lookup fails. Only the number is read."""
    base = _agent_setting(agent_repo, "LLM_BASE_URL").rstrip("/")
    key = _agent_api_key(agent_repo)
    if not key or urllib.parse.urlsplit(base).hostname != "openrouter.ai":
        return None
    req = urllib.request.Request(base + "/key", headers={"Authorization": f"Bearer {key}"})
    try:
        with opener(req, timeout=30) as resp:
            usage = json.loads(resp.read().decode("utf-8"))["data"]["usage"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if isinstance(usage, bool) or not isinstance(usage, (int, float)):
        return None
    return float(usage)


def write_summary(coverages: list[dict], meta: dict, path: Path,
                  stale: list[dict] | None = None) -> None:
    lines = [
        "# Specimen audit summary",
        "",
        "Generated by `scripts/run_specimen_audits.py`. Do not edit by hand.",
        "",
        f"- mumei-agent: `{meta['mumei_agent_commit']}`",
        f"- mumei: `{meta['mumei_commit']}` (`{meta['mumei_version']}`)",
        f"- LLM provider configured: `{meta['llm_configured']}`",
        f"- Mode: {'with LLM' if meta['llm_configured'] else 'no LLM'}",
    ]
    if meta.get("llm_model"):
        lines.append(f"- LLM: `{meta['llm_model']}` via `{meta['llm_endpoint']}`")
    for key, label in (("audit_seconds", "Audit time"), ("llm_cost_usd", "LLM cost")):
        if meta.get(key) is not None:
            value = f"{meta[key]:.0f} s" if key == "audit_seconds" else f"${meta[key]:.4f}"
            lines.append(f"- {label}: {value}")
    lines += [
        f"- Command: `{meta['command']}`",
        f"- Generated: {meta['generated_at']}",
    ]
    if meta.get("rescored_at"):
        lines.append(f"- Rescored from the committed audit output: {meta['rescored_at']}")
    lines += [
        "",
        "## How defects are scored",
        "",
        "A finding matches a planted defect when it is reported for the defect's file and names the defect's",
        "function. `detected` means the finding text also carries a keyword for the defect's category;",
        "`function_flagged` means the audit flagged that function for something else; `missed` means nothing.",
        "\"Target\" categories are the audit scoring categories in `TARGET_CATEGORIES`:",
        ", ".join(f"`{category}`" for category in sorted(TARGET_CATEGORIES)) + ".",
        "Findings that match no planted defect are listed per specimen in `audit/coverage.json`",
        "under `unmatched_findings`; they are either extra real issues or false positives and need human review.",
        "",
        "## How findings are scored",
        "",
        "Each finding (counterexample entries excluded, they support another finding) gets one status:",
        "`defect_evidence` when it is the category evidence for a planted defect; otherwise the verdict of",
        "a reviewed ruling under `finding_reviews` in `scoreboard/adjudications.json` — `real` when it points",
        "at a real problem (including a planted defect it was not keyword-matched to), `false_positive` when",
        "it does not — or `unreviewed`. Precision is (defect evidence + real) / findings. While findings are",
        "unreviewed it is shown as a range: unreviewed counted as false positives, then as real.",
        "",
        "## How fixed variants are scored",
        "",
        "A specimen may ship a `fixed.patch` that repairs every planted defect without other changes; its",
        "`repro.sh` then reproduces none of them. The fixed copy is audited the same way (output in",
        "`audit/fixed/`). Every finding on it is a legacy false alarm unless a `finding_reviews` ruling marks it",
        "`real` (a problem the patch leaves in place). \"Still reported\" counts planted defects whose",
        "category evidence the audit keeps reporting after the fix. The decomposition uses the raw audit",
        "kinds the runner reads: non-real `verification_violations` are code-evidence false alarms. Other",
        "kinds are displayed by kind without assigning them one shared semantic; they remain in the",
        "legacy total when no ruling marks them real.",
        "",
        "## Per specimen",
        "",
        "| Specimen | Defects | Detected | Function flagged | Missed | Target-category detected | Unmatched findings | Findings | Precision |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    agg = aggregate(coverages)
    totals = agg["totals"]
    tgt_total = totals["target_total"]
    tgt_det = totals["target_detected"]
    unmatched_total = totals["unmatched"]
    fc_total = agg["findings"]
    by_cat = agg["by_category"]
    by_lang = agg["by_language"]
    for cov in coverages:
        c = cov["counts"]
        tgt = [r for r in cov["defects"] if r["in_target_category"]]
        td = sum(1 for r in tgt if r["status"] == "detected")
        rel = f"{cov['language']}/{cov['specimen']}"
        lines.append(
            f"| [{cov['specimen']}]({rel}/audit/audit.md) | {c['total']} | {c['detected']} | {c['function_flagged']} | "
            f"{c['missed']} | {td}/{len(tgt)} | {len(cov['unmatched_findings'])} | "
            f"{(cov.get('finding_counts') or {}).get('total', 0)} | {fmt_precision(cov.get('finding_counts'))} |"
        )
    lines.append(
        f"| **Total** | **{totals['total']}** | **{totals['detected']}** | **{totals['function_flagged']}** | "
        f"**{totals['missed']}** | **{tgt_det}/{tgt_total}** | **{unmatched_total}** | "
        f"**{fc_total['total']}** | **{fmt_precision(fc_total)}** |"
    )
    lines += [
        "",
        f"Detected overall: {totals['detected']}/{totals['total']} ({pct(totals['detected'], totals['total'])}); "
        f"target categories: {tgt_det}/{tgt_total} ({pct(tgt_det, tgt_total)}).",
        "",
        f"Findings: {fc_total['total']} — defect evidence {fc_total['defect_evidence']}, "
        f"real {fc_total['real']}, false positive {fc_total['false_positive']}, "
        f"unreviewed {fc_total['unreviewed']}; precision {fmt_precision(fc_total)}.",
        "",
    ]
    adjudication = aggregate_adjudication(agg, len(stale or []))
    if adjudication["state"] == "complete":
        readiness = ("complete — all non-evidence findings have up-to-date rulings. Precision and "
                     "fixed-code false-alarm counts use current human rulings; detection counts "
                     "remain matcher outputs.")
    else:
        readiness = ("incomplete — "
                     f"unreviewed finding count {adjudication['unreviewed_findings']}; "
                     f"stale finding review count {adjudication['stale_finding_reviews']}. "
                     "Precision ranges and fixed-code false-alarm counts are runner scores, not "
                     "a fresh human-confirmed adjudication; detection counts are matcher outputs "
                     "either way.")
    lines += [
        "## Adjudication readiness",
        "",
        f"Finding adjudication: {readiness}",
        "",
    ]
    fixed_covs = [cov for cov in coverages if cov.get("fixed")]
    if fixed_covs:
        fx_total = agg["fixed"]
        lines += [
            "## Fixed variants",
            "",
            "| Specimen | Defects fixed | Findings on fixed code | Reviewed real | Legacy false alarms | Code-evidence false alarms | Non-code findings by kind | Still reported |",
            "|---|---:|---:|---:|---:|---:|---:|---|",
        ]
        for cov in fixed_covs:
            fx = cov["fixed"]
            lines.append(
                f"| [{cov['specimen']}]({cov['language']}/{cov['specimen']}/audit/fixed/audit.md) | "
                f"{fx['defects']} | {fx['finding_counts']['total']} | {fx['finding_counts']['real']} | "
                f"{fx['false_alarms']} | {fixed_decomposition(fx)['code_evidence_false_alarms']} | "
                f"{format_non_code_kind_counts(fixed_decomposition(fx)['non_code_kind_counts'], '—')} | "
                f"{', '.join(fx['still_reported']) or '—'} |"
            )
        lines += [
            f"| **Total** | **{fx_total['defects']}** | **{fx_total['findings']}** | **{fx_total['real']}** | "
            f"**{fx_total['false_alarms']}** | **{fx_total['code_evidence_false_alarms']}** | "
            f"**{format_non_code_kind_counts(fx_total['non_code_kind_counts'], '—')}** | **{fx_total['still_reported']}** |",
            "",
            f"Fixed variants: {fx_total['specimens']} of {len(coverages)} specimens; "
            f"{fx_total['false_alarms']} legacy false alarms on fixed code ({fixed_kind_breakdown(fx_total)}).",
            "",
        ]
        fixed_findings = [(cov["specimen"], rec) for cov in fixed_covs for rec in cov["fixed"]["findings"]]
        if fixed_findings:
            lines += [
                "| Specimen | File | Raw kind | Status | Finding on fixed code |",
                "|---|---|---|---|---|",
            ]
            for specimen, rec in fixed_findings:
                status = "real" if rec["status"] == "real" else "legacy false alarm"
                lines.append(
                    f"| {specimen} | `{rec['file']}` | `{rec['kind']}` | {status} | {_md_cell(rec['text'], 200)} |"
                )
            lines.append("")
    lines += [
        "## Per language",
        "",
        "| Language | Defects | Detected | Detected or function flagged | Target-category detected |",
        "|---|---:|---:|---:|---:|",
    ]
    for lang, v in sorted(by_lang.items()):
        lines.append(
            f"| {lang} | {v['total']} | {v['detected']} ({pct(v['detected'], v['total'])}) | "
            f"{v['flagged']} ({pct(v['flagged'], v['total'])}) | "
            f"{v['target_detected']}/{v['target_total']} ({pct(v['target_detected'], v['target_total'])}) |"
        )
    lines += [
        "",
        "## Per category",
        "",
        "| Category | Target | Defects | Detected | Function flagged | Missed |",
        "|---|:---:|---:|---:|---:|---:|" ,
    ]
    for cat, v in sorted(by_cat.items(), key=lambda kv: (kv[0] not in TARGET_CATEGORIES, kv[0])):
        lines.append(
            f"| {cat} | {'yes' if cat in TARGET_CATEGORIES else ''} | {v['total']} | {v['detected']} | "
            f"{v['function_flagged']} | {v['missed']} |"
        )
    reviewed = [(cov["specimen"], rec) for cov in coverages for rec in cov.get("findings") or []
                if rec["status"] != "defect_evidence"]
    if reviewed:
        lines += [
            "",
            "## Findings that are not defect evidence",
            "",
            "| Specimen | File | Status | Finding | Reason |",
            "|---|---|---|---|---|",
        ]
        for specimen, rec in reviewed:
            lines.append(
                f"| {specimen} | `{rec['file']}` | {rec['status']} | {_md_cell(rec['text'], 160)} | "
                f"{_md_cell(rec.get('reason', ''), 200)} |"
            )
    if stale:
        lines += [
            "",
            "## Stale finding reviews",
            "",
            "These rulings matched no finding in the available no-LLM or with-LLM audit output. Update or remove them.",
            "",
            "| Specimen | File | Finding contains | Verdict |",
            "|---|---|---|---|",
        ]
        for r in stale:
            lines.append(f"| {r['specimen']} | `{r['file']}` | {_md_cell(r['finding_contains'], 160)} | {r['verdict']} |")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _md_cell(text: str, limit: int) -> str:
    text = " ".join(str(text).split()).replace("|", "\\|")
    return text if len(text) <= limit else text[:limit - 1] + "…"


# ---------------------------------------------------------------------------
# Benchmark history and scoreboard
# ---------------------------------------------------------------------------

SCOREBOARD_START = "<!-- scoreboard:start -->"
SCOREBOARD_END = "<!-- scoreboard:end -->"


def _specimen_files(specimen_dir: Path) -> list[Path]:
    """Files that make up a specimen, excluding the OUTPUT_DIRS outputs.

    Git-tracked files when specimen_dir lives under the repo; everything on
    disk (except OUTPUT_DIRS) otherwise, so corpus_info also works on scratch dirs.
    """
    try:
        return tracked_files(specimen_dir)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return sorted(f for f in specimen_dir.rglob("*")
                      if f.is_file() and f.relative_to(specimen_dir).parts[0] not in OUTPUT_DIRS)


def corpus_info(root: Path) -> dict:
    """Specimen/defect counts plus a hash of every specimen file under root.

    Hashes the full specimen content (not just DEFECTS.json) so a source
    change with unchanged ground truth still produces a new run key.
    """
    h = hashlib.sha256()
    dirs = sorted(d for d in root.glob("*/*")
                  if d.is_dir() and (d / "DEFECTS.json").is_file())
    defects = 0
    files: list[Path] = []
    for d in dirs:
        defects += len(json.loads((d / "DEFECTS.json").read_bytes())["defects"])
        files.extend(_specimen_files(d))
    for f in sorted(set(files), key=lambda p: p.as_posix()):
        try:
            rel = f.relative_to(root).as_posix()
        except ValueError:
            rel = f.as_posix()
        h.update(rel.encode())
        h.update(b"\0")
        h.update(f.read_bytes())
        h.update(b"\0")
    return {"specimens": len(dirs), "defects": defects, "hash": h.hexdigest()}


ADJUDICATIONS_FILE = "adjudications.json"
AUDIT_COMMAND = "mumei-agent audit --code-file <specimen-dir> --format json|markdown --fail-on never"


def load_adjudications(root: Path) -> list[dict]:
    """Manual rulings for keyword matches that are not real category evidence.

    Validates eagerly: a ruling naming an unknown defect id or an unsupported
    verdict fails loudly instead of silently doing nothing.
    """
    path = root / "scoreboard" / ADJUDICATIONS_FILE
    if not path.is_file():
        return []
    entries = json.loads(path.read_text(encoding="utf-8")).get("adjudications") or []
    known_ids = {
        d["id"]
        for f in root.glob("*/*/DEFECTS.json")
        for d in json.loads(f.read_bytes())["defects"]
    }
    for a in entries:
        if a.get("verdict") != "not_category_evidence":
            raise SystemExit(
                f"{path}: adjudication for {a.get('defect')!r}: "
                f"unsupported verdict {a.get('verdict')!r}")
        if a.get("defect") not in known_ids:
            raise SystemExit(
                f"{path}: adjudication references unknown defect {a.get('defect')!r}")
    return entries


def load_finding_reviews(root: Path, filename: str = ADJUDICATIONS_FILE,
                         extra_fields: tuple[str, ...] = ()) -> list[dict]:
    """Reviewed verdicts for findings that are not category evidence.

    Validated eagerly: a ruling for an unknown specimen or file, with an
    unsupported verdict, a missing field, or a duplicate key fails loudly.
    `extra_fields` are further required fields that are part of the key
    (the baseline reviews add `tool`).
    """
    path = root / "scoreboard" / filename
    if not path.is_file():
        return []
    entries = json.loads(path.read_text(encoding="utf-8")).get("finding_reviews") or []
    specimen_dirs = {d.name: d for d in root.glob("*/*") if (d / "DEFECTS.json").is_file()}
    seen: set[tuple[str, ...]] = set()
    for r in entries:
        for field in extra_fields + ("specimen", "file", "finding_contains", "verdict", "reason"):
            if not isinstance(r.get(field), str) or not r[field].strip():
                raise SystemExit(f"{path}: finding review {r!r}: missing or empty {field!r}")
        if r["verdict"] not in FINDING_VERDICTS:
            raise SystemExit(f"{path}: finding review for {r['specimen']}/{r['file']}: "
                             f"unsupported verdict {r['verdict']!r}")
        sdir = specimen_dirs.get(r["specimen"])
        if sdir is None:
            raise SystemExit(f"{path}: finding review references unknown specimen {r['specimen']!r}")
        if not (sdir / r["file"]).is_file():
            raise SystemExit(f"{path}: finding review references unknown file "
                             f"{r['specimen']}/{r['file']}")
        key = tuple(r[f] for f in extra_fields) + review_key(r)
        if key in seen:
            raise SystemExit(f"{path}: duplicate finding review {key!r}")
        seen.add(key)
    return entries


def load_history(path: Path) -> dict:
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"schema": HISTORY_SCHEMA, "runs": []}


def scoring_hash(root: Path) -> str:
    """Hash of the adjudications file (empty input when absent).

    Part of the run key so a ruling change can't silently overwrite a run
    whose totals it changed."""
    path = root / "scoreboard" / ADJUDICATIONS_FILE
    data = path.read_bytes() if path.is_file() else b""
    return hashlib.sha256(data).hexdigest()


LEGACY_TARGET_DEFINITION = "legacy-unversioned-target-definition"


def target_definition() -> list[str]:
    return sorted(TARGET_CATEGORIES)


def target_definition_hash() -> str:
    """Stable hash of the audit target-category definition.

    Kept separate from scoring_hash because target definition changes alter
    the denominator even when adjudication content is unchanged."""
    canonical = json.dumps(
        {"target_categories": target_definition()},
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def entry_llm(entry: dict) -> bool:
    """Whether a history run was audited with an LLM provider configured.

    Entries written before the `llm` field existed infer it from
    `llm_configured`; entries with neither default to the no-LLM series."""
    if "llm" in entry:
        return bool(entry["llm"])
    return bool(entry.get("llm_configured"))


def latest_by_mode(runs: list[dict]) -> dict[bool, dict | None]:
    """The newest run per mode: {False: no-LLM run, True: with-LLM run}."""
    latest: dict[bool, dict | None] = {False: None, True: None}
    for run in runs:
        latest[entry_llm(run)] = run
    return latest


RUN_STATS = ("audit_seconds", "llm_cost_usd")


def prior_run_stats(runs: list[dict], llm: bool, generated_at: str | None = None) -> dict:
    """Latest persisted audit cost/time for a mode, skipping newer rescore entries
    that did not carry those measurements yet. When ``generated_at`` is given,
    only measurements from that exact audit run are provenance-compatible."""
    for run in reversed(runs):
        if entry_llm(run) != llm:
            continue
        if generated_at is not None and run.get("generated_at") != generated_at:
            continue
        stats = {key: run[key] for key in RUN_STATS if run.get(key) is not None}
        if stats:
            return stats
    return {}


def history_entry(coverages: list[dict], meta: dict, corpus: dict,
                  score_hash: str, stale_count: int = 0) -> dict:
    agg = aggregate(coverages)
    t = agg["totals"]
    entry = {
        "generated_at": meta["generated_at"],
        "mumei_agent_commit": meta["mumei_agent_commit"],
        "mumei_commit": meta["mumei_commit"],
        "mumei_version": meta["mumei_version"],
        "llm_configured": meta["llm_configured"],
        "llm": bool(meta["llm_configured"]),
        "corpus": corpus,
        "scoring_hash": score_hash,
        "target_categories": target_definition(),
        "target_definition_hash": target_definition_hash(),
        "totals": {k: t[k] for k in ("total", "detected", "function_flagged",
                                    "missed",
                                    "target_total", "target_detected")},
        "by_language": {
            lang: {"total": v["total"], "detected": v["detected"], "flagged": v["flagged"],
                   "target_total": v["target_total"], "target_detected": v["target_detected"]}
            for lang, v in agg["by_language"].items()
        },
        "by_category": {
            cat: {"total": v["total"], "detected": v["detected"], "in_target": v["in_target"]}
            for cat, v in agg["by_category"].items()
        },
        "specimens": {
            cov["specimen"]: {"language": cov["language"],
                              "total": cov["counts"]["total"],
                              "detected": cov["counts"]["detected"],
                              "function_flagged": cov["counts"]["function_flagged"]}
            for cov in coverages
        },
        "findings": agg["findings"],
        "stale_finding_reviews": stale_count,
        "adjudication": aggregate_adjudication(agg, stale_count),
    }
    if agg["fixed"]["specimens"]:
        entry["fixed"] = agg["fixed"]
    if meta.get("rescored_at"):
        entry["rescored_at"] = meta["rescored_at"]
    for key in ("llm_model", "llm_endpoint") + RUN_STATS:
        if meta.get(key) is not None:
            entry[key] = meta[key]
    return entry


def record_run(history_path: Path, entry: dict) -> dict:
    """Append a run to history.json, replacing the latest entry of the same
    LLM mode in place when the run key (agent commit, mumei commit, corpus
    hash, scoring hash, target definition hash, llm mode) is unchanged."""
    hist = load_history(history_path)
    runs = hist.setdefault("runs", [])
    hist["schema"] = HISTORY_SCHEMA
    empty_hash = hashlib.sha256(b"").hexdigest()
    key = (entry.get("mumei_agent_commit"), entry.get("mumei_commit"),
           (entry.get("corpus") or {}).get("hash"),
           entry.get("scoring_hash", empty_hash),
           entry.get("target_definition_hash", LEGACY_TARGET_DEFINITION),
           entry_llm(entry))
    same_mode = [i for i, run in enumerate(runs) if entry_llm(run) == entry_llm(entry)]
    if same_mode:
        i = same_mode[-1]
        last = runs[i]
        last_key = (last.get("mumei_agent_commit"), last.get("mumei_commit"),
                    (last.get("corpus") or {}).get("hash"),
                    last.get("scoring_hash", empty_hash),
                    last.get("target_definition_hash", LEGACY_TARGET_DEFINITION),
                    entry_llm(last))
        if last_key == key:
            if entry.get("rescored_at"):
                for stat in RUN_STATS:
                    if stat not in entry and stat in last:
                        entry[stat] = last[stat]
            runs[i] = entry
        else:
            runs.append(entry)
    else:
        runs.append(entry)
    history_path.parent.mkdir(parents=True, exist_ok=True)
    history_path.write_text(json.dumps(hist, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8")
    return hist


def _esc(text: Any) -> str:
    return (str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def svg_placeholder(text: str = "No benchmark runs yet", width: int = 720,
                    height: int = 200) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'font-family="sans-serif">\n'
        f'  <rect width="{width}" height="{height}" fill="white"/>\n'
        f'  <text x="{width // 2}" y="{height // 2}" font-size="18" fill="#57606a" '
        f'text-anchor="middle">{_esc(text)}</text>\n'
        f'</svg>\n'
    )


def _legend_layout(entries: list[tuple[str, str]], x0: int, y0: int,
                   max_x: float) -> list[tuple[float, float, str, str]]:
    """Lay out legend (name, color) entries left to right starting at (x0, y0),
    wrapping to a new row when the next entry would cross max_x.
    Returns (x, y, name, color) per entry."""
    laid_out: list[tuple[float, float, str, str]] = []
    lx, ly = x0, y0
    for name, color in entries:
        entry_w = 18 + int(6.5 * len(name)) + 24
        if lx != x0 and lx + entry_w > max_x:
            lx = x0
            ly += 18
        laid_out.append((lx, ly, name, color))
        lx += entry_w
    return laid_out


# Bar colors per mode: (detected, detected or flagged)
_MODE_COLORS = {
    False: ("#2f81f7", "#bf8700"),
    True: ("#8250df", "#cf222e"),
}
_MODE_LABEL = {False: "No LLM", True: "With LLM"}
_MUTED = "#afb8c1"


def _mode_provenance(mode: bool, run: dict) -> str:
    label = _MODE_LABEL[mode]
    if mode and run.get("llm_model"):
        label += f" ({run['llm_model']})"
    parts = [label]
    date = (run.get("generated_at") or "")[:10]
    if date:
        parts.append(date)
    if run.get("mumei_agent_commit"):
        parts.append(f"mumei-agent {str(run['mumei_agent_commit'])[:7]}")
    if run.get("mumei_commit"):
        parts.append(f"mumei {str(run['mumei_commit'])[:7]}")
    return " · ".join(parts)


def svg_by_language(modes: dict[bool, dict | None]) -> str:
    """Grouped horizontal bars per language: one detected/detected-or-flagged
    group per mode (no LLM / with LLM). Modes without runs draw no bars."""
    nollm, llm = modes.get(False), modes.get(True)
    if nollm is None and llm is None:
        return svg_placeholder()
    present = [m for m in (False, True) if modes.get(m) is not None]
    langs = sorted({lang for m in present for lang in modes[m]["by_language"]})
    subtitles = ["Latest committed scoreboard run"]
    subtitles += [_mode_provenance(mode, modes[mode]) for mode in (False, True) if modes.get(mode)]

    W = 720
    label_w, bar_w, bar_h, gap = 150, 460, 15, 5
    bars_per_row = 2 * len(present)
    row_h = bars_per_row * (bar_h + gap) + 12
    top = max(78, 62 + 17 * (len(subtitles) - 1))
    x0 = label_w
    n_rows = len(langs) + 1
    axis_y = top + row_h * n_rows + 6

    legend_entries: list[tuple[str, str]] = []
    for mode in (False, True):
        if modes.get(mode) is None:
            legend_entries.append((f"{_MODE_LABEL[mode]} (not run yet)", _MUTED))
        else:
            det_color, flag_color = _MODE_COLORS[mode]
            legend_entries.append((f"{_MODE_LABEL[mode]}: detected", det_color))
            legend_entries.append(
                (f"{_MODE_LABEL[mode]}: detected or function-flagged", flag_color))
    legend = _legend_layout(legend_entries, x0, axis_y + 36, W - 20)
    H = max(axis_y + 104, int(max(y for _, y, _, _ in legend)) + 12 + 12)

    def bar(y: int, n: int, d: int, color: str) -> str:
        p = 100 * n / d if d else 0.0
        w = bar_w * p / 100
        return (
            f'  <rect x="{x0}" y="{y}" width="{w:.1f}" height="{bar_h}" fill="{color}"/>\n'
            f'  <text x="{x0 + w + 6:.1f}" y="{y + bar_h - 3}" font-size="11" '
            f'fill="#24292f">{_esc(f"{n}/{d} · {p:.0f}%")}</text>\n'
        )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif">',
        f'  <rect width="{W}" height="{H}" fill="white"/>',
        f'  <text x="20" y="28" font-size="17" font-weight="bold" fill="#24292f">'
        f'Specimen benchmark — detection by language</text>',
    ]
    for i, subtitle in enumerate(subtitles):
        parts.append(f'  <text x="20" y="{45 + 17 * i}" font-size="12" fill="#57606a">'
                     f'{_esc(subtitle)}</text>')
    for step in (0, 25, 50, 75, 100):
        gx = x0 + bar_w * step / 100
        parts.append(
            f'  <line x1="{gx:.1f}" y1="{top - 4}" x2="{gx:.1f}" y2="{axis_y}" '
            f'stroke="#d0d7de" stroke-width="1"/>')
        parts.append(
            f'  <text x="{gx:.1f}" y="{axis_y + 16}" font-size="10" fill="#57606a" '
            f'text-anchor="middle">{step}%</text>')

    def lang_values(mode_run: dict | None, lang: str) -> tuple[int, int, int] | None:
        if mode_run is None:
            return None
        if lang == "overall":
            t = mode_run["totals"]
            return (t["total"], t["detected"], t["detected"] + t["function_flagged"])
        v = mode_run["by_language"].get(lang)
        if v is None:
            return None
        return (v["total"], v["detected"], v["flagged"])

    for i, lang in enumerate(langs + ["overall"]):
        y = top + i * row_h
        weight = "bold" if lang == "overall" else "normal"
        parts.append(
            f'  <text x="{x0 - 10}" y="{y + bar_h + gap // 2}" font-size="12" '
            f'font-weight="{weight}" fill="#24292f" text-anchor="end">{_esc(lang)}</text>')
        slot = 0
        for mode in (False, True):
            values = lang_values(modes.get(mode), lang)
            if values is None:
                continue
            total, det, flag = values
            det_color, flag_color = _MODE_COLORS[mode]
            parts.append(bar(y + slot * (bar_h + gap), det, total, det_color))
            parts.append(bar(y + (slot + 1) * (bar_h + gap), flag, total, flag_color))
            slot += 2

    for lx, ly, name, color in legend:
        parts.append(f'  <rect x="{lx}" y="{ly}" width="12" height="12" fill="{color}"/>')
        parts.append(f'  <text x="{lx + 18}" y="{ly + 11}" font-size="11" '
                     f'fill="#24292f">{_esc(name)}</text>')
    parts.append('</svg>')
    return "\n".join(parts) + "\n"


def svg_history(runs: list[dict]) -> str:
    """Line chart of detected %, target detected %, detected-or-flagged % per
    run, split into one series per mode (solid = no LLM, dashed = with LLM).
    A mode with no runs appears in the legend only, marked "(not run yet)"."""
    if not runs:
        return svg_placeholder()
    mode_runs = {False: [(i, r) for i, r in enumerate(runs) if not entry_llm(r)],
                 True: [(i, r) for i, r in enumerate(runs) if entry_llm(r)]}
    W = 720
    left, right, top = 60, 30, 60

    metrics = [
        ("detected", "#2f81f7",
         lambda r: 100 * r["totals"]["detected"] / r["totals"]["total"]
         if r["totals"]["total"] else 0.0),
        ("target detected", "#1a7f37",
         lambda r: 100 * r["totals"]["target_detected"] / r["totals"]["target_total"]
         if r["totals"]["target_total"] else 0.0),
        ("detected or flagged", "#bf8700",
         lambda r: 100 * (r["totals"]["detected"] + r["totals"]["function_flagged"])
         / r["totals"]["total"] if r["totals"]["total"] else 0.0),
    ]

    # Legend entries are known up front: three metric series per mode with
    # runs, or a single muted "(not run yet)" entry per empty mode. Lay them
    # out so `bottom` grows to fit every row below the x labels.
    legend_entries: list[tuple[str, str]] = []
    for mode in (False, True):
        if not mode_runs[mode]:
            legend_entries.append((f"{_MODE_LABEL[mode]} (not run yet)", _MUTED))
        else:
            suffix = "" if mode is False else " (with LLM)"
            for name, color, _fn in metrics:
                legend_entries.append((f"{name}{suffix}", color))
    probe = _legend_layout(legend_entries, left, 0, W - right)
    legend_rows = int(max(y for _, y, _, _ in probe)) // 18 + 1
    # 48px for the two-line x labels, 18px per legend row, 12px bottom padding;
    # a single legend row keeps the historical bottom=88 so output is unchanged.
    plot_w, plot_h = W - left - right, 212
    bottom = max(88, 48 + 18 * legend_rows + 12)
    H = top + plot_h + bottom
    legend = [(x, top + plot_h + 48 + y, n, c) for x, y, n, c in probe]

    def xy(i: int, pct_val: float) -> tuple[float, float]:
        x = left + (plot_w * i / (len(runs) - 1) if len(runs) > 1 else plot_w / 2)
        y = top + plot_h * (1 - pct_val / 100)
        return x, y

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif">',
        f'  <rect width="{W}" height="{H}" fill="white"/>',
        f'  <text x="20" y="28" font-size="17" font-weight="bold" fill="#24292f">'
        f'Specimen benchmark — detection over runs</text>',
    ]
    for step in (0, 25, 50, 75, 100):
        gy = top + plot_h * (1 - step / 100)
        parts.append(f'  <line x1="{left}" y1="{gy:.1f}" x2="{W - right}" y2="{gy:.1f}" '
                     f'stroke="#d0d7de" stroke-width="1"/>')
        parts.append(f'  <text x="{left - 8}" y="{gy + 4:.1f}" font-size="10" '
                     f'fill="#57606a" text-anchor="end">{step}%</text>')

    for mode in (False, True):
        series_runs = mode_runs[mode]
        if not series_runs:
            continue
        suffix = "" if mode is False else " (with LLM)"
        dash = ' stroke-dasharray="5 3"' if mode else ""
        for name, color, fn in metrics:
            pts = [xy(i, fn(r)) for i, r in series_runs]
            if len(pts) > 1:
                d = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
                parts.append(f'  <polyline points="{d}" fill="none" stroke="{color}" '
                             f'stroke-width="2"{dash}/>')
            for x, y in pts:
                parts.append(f'  <circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{color}"/>')
    # one x label per run, at the run's global (chronological) index
    seen_x: set[float] = set()
    for i, r in enumerate(runs):
        x, _ = xy(i, 0)
        if x in seen_x:
            continue
        seen_x.add(x)
        sha = (r.get("mumei_agent_commit") or "?")[:7]
        date = (r.get("generated_at") or "")[:10]
        tag = _MODE_LABEL[entry_llm(r)]
        parts.append(f'  <text x="{x:.1f}" y="{H - bottom + 18}" font-size="10" '
                     f'fill="#57606a" text-anchor="middle">'
                     f'<tspan x="{x:.1f}" dy="0">{_esc(sha)}</tspan>'
                     f'<tspan x="{x:.1f}" dy="12">{_esc(date)} · {tag}</tspan></text>')
    for lx, ly, name, color in legend:
        parts.append(f'  <rect x="{lx}" y="{ly}" width="12" height="12" fill="{color}"/>')
        parts.append(f'  <text x="{lx + 18}" y="{ly + 11}" font-size="11" '
                     f'fill="#24292f">{_esc(name)}</text>')
    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _sha7(value: Any) -> str:
    return (str(value) if value else "?")[:7]


def readme_block_specimens(history: dict) -> str:
    runs = history.get("runs") or []
    lines = [
        "## Scoreboard",
        "",
        "![Detection by language](scoreboard/by_language.svg)",
        "",
        "![Detection over runs](scoreboard/history.svg)",
        "",
    ]
    if not runs:
        lines += ["No benchmark runs yet. The charts fill in after the first full run.", ""]
    else:
        modes = latest_by_mode(runs)
        for mode in (False, True):
            run = modes[mode]
            label = "with LLM" if mode else "no LLM"
            if run is not None and run.get("llm_model"):
                label += f" (`{run['llm_model']}`)"
            if run is None:
                lines.append(f"Latest run — {label}: not run yet.")
            else:
                lines.append(
                    f"Latest run — {label}: mumei-agent `{_sha7(run.get('mumei_agent_commit'))}` · "
                    f"mumei `{_sha7(run.get('mumei_commit'))}` ({run.get('mumei_version')}) · "
                    f"{run.get('generated_at')}"
                )
                fc = run.get("findings")
                if fc:
                    lines.append(
                        f"Findings — {label}: {fc['total']} (defect evidence {fc['defect_evidence']}, "
                        f"real {fc['real']}, false positive {fc['false_positive']}, "
                        f"unreviewed {fc['unreviewed']}) · precision {fmt_precision(fc)}"
                    )
                fx = run.get("fixed")
                if fx:
                    lines.append(
                        f"Fixed variants — {label}: {fx['specimens']} specimens ({fx['defects']} defects fixed) · "
                        f"{fx['false_alarms']} legacy false alarms in {fx['findings']} findings on fixed code "
                        f"({fixed_kind_breakdown(fx)}) · "
                        f"{fx['still_reported']} defects still reported"
                    )
                lines.append("")
        lines += [
            "",
            "| Language | Defects | No LLM detected | No LLM detected or flagged | With LLM detected | With LLM detected or flagged |",
            "|---|---:|---:|---:|---:|---:|",
        ]
        langs = sorted({lang for m in modes.values() if m for lang in m["by_language"]})

        def cells(lang: str, mode: bool) -> tuple[str, str]:
            run = modes[mode]
            if run is None:
                return "—", "—"
            if lang == "overall":
                t = run["totals"]
                total, det, flag = (t["total"], t["detected"],
                                    t["detected"] + t["function_flagged"])
            else:
                v = run["by_language"].get(lang)
                if v is None:
                    return "—", "—"
                total, det, flag = v["total"], v["detected"], v["flagged"]
            return (f"{det}/{total} ({pct(det, total)})",
                    f"{flag}/{total} ({pct(flag, total)})")

        def defects_cell(lang: str) -> str:
            """Defect totals from each mode that has this language; when the
            modes disagree, show both rather than mixing one mode's total with
            the other's results."""
            totals: dict[bool, int] = {}
            for mode, run in modes.items():
                if run is None:
                    continue
                if lang == "overall":
                    totals[mode] = run["totals"]["total"]
                elif lang in run["by_language"]:
                    totals[mode] = run["by_language"][lang]["total"]
            if not totals:
                return "0"
            if len(set(totals.values())) == 1:
                return str(next(iter(totals.values())))
            return " / ".join(
                f"{totals[m]} ({_MODE_LABEL[m]})"
                for m in (False, True) if m in totals
            )

        for lang in langs + ["overall"]:
            d_nl, f_nl = cells(lang, False)
            d_ll, f_ll = cells(lang, True)
            if lang == "overall":
                lines.append(
                    f"| **Total** | **{defects_cell(lang)}** | **{d_nl}** | **{f_nl}** | "
                    f"**{d_ll}** | **{f_ll}** |"
                )
            else:
                lines.append(
                    f"| {lang} | {defects_cell(lang)} | {d_nl} | {f_nl} | {d_ll} | {f_ll} |"
                )
        for mode in (False, True):
            if modes[mode] is None:
                lines += ["", f"_{_MODE_LABEL[mode]}: not run yet._"]
        lines += [
            "",
            "Recent runs:",
            "",
            "| Date | LLM | mumei-agent | mumei | Defects | Detected % | Target detected | Flagged % | Precision | False alarms on fixed code | Adjudication |",
            "|---|---|---|---|---|---:|---:|---:|---:|---:|---|",
        ]
        for r in reversed(runs[-10:]):
            rt = r["totals"]
            date = (r.get('generated_at') or '')[:10]
            if r.get("rescored_at"):
                date += f" (rescored {r['rescored_at'][:10]})"
            lines.append(
                f"| {date} | "
                f"{'yes' if entry_llm(r) else 'no'} | "
                f"`{_sha7(r.get('mumei_agent_commit'))}` | "
                f"`{_sha7(r.get('mumei_commit'))}` | {rt['total']} | "
                f"{pct(rt['detected'], rt['total'])} | "
                f"{rt['target_detected']}/{rt['target_total']} ({pct(rt['target_detected'], rt['target_total'])}) | "
                f"{pct(rt['detected'] + rt['function_flagged'], rt['total'])} | "
                f"{fmt_precision(r.get('findings'))} | {fmt_fixed(r.get('fixed'))} | "
                f"{fmt_adjudication(r)} |"
            )
        target_totals = sorted({r["totals"].get("target_total") for r in runs if r.get("totals")})
        if len(target_totals) > 1:
            lines += [
                "",
                "Target-denominator note: this history mixes target definitions with "
                + " and ".join(str(v) for v in target_totals)
                + " planted target defects; compare target percentages only within the same denominator. "
                + "Versioned rows record the sorted `target_categories` and a `target_definition_hash`; "
                + "rows without them are legacy unversioned entries and are not overwritten when the target definition changes.",
            ]
        lines.append("")
    lines += [
        "Per-specimen details and scoring rules: [AUDIT_SUMMARY.md](AUDIT_SUMMARY.md) (no LLM) and",
        "[AUDIT_SUMMARY_WITH_LLM.md](AUDIT_SUMMARY_WITH_LLM.md) (with LLM).",
        "",
        "Re-run:",
        "",
        "```bash",
        "python3 scripts/run_specimen_audits.py            # needs a mumei binary; set MUMEI_BIN",
        "                                                # or build ../mumei (cargo build)",
        "python3 scripts/run_specimen_audits.py --render-only   # re-render charts/READMEs only",
        "```",
        "",
        "The scoreboard tracks two series: audits run without an LLM provider and audits run with",
        "one. To record a with-LLM run, configure an LLM provider for mumei-agent — `LLM_API_KEY`",
        "(or `OPENAI_API_KEY`), plus `LLM_BASE_URL` / `LLM_MODEL` as needed, or a `.env` file in the",
        "agent repo — and re-run the full audit. A with-LLM run writes to `audit/with-llm/` and records",
        "the model, audit time and (on OpenRouter) cost. Each mode keeps its own history entries and the",
        "tables above show the latest run of each side by side.",
        "",
        "Precision is (defect evidence + findings reviewed as real) / findings; it is a range while some",
        "findings are unreviewed, and `—` for runs recorded before findings were classified. Review",
        "verdicts live under `finding_reviews` in `scoreboard/adjudications.json`; after editing them, run",
        "`python3 scripts/run_specimen_audits.py --rescore` to re-score the committed audit output.",
        "When the generated adjudication readiness is incomplete, precision and fixed-alarm totals are",
        "runner scores rather than fresh human-confirmed adjudications. Runs recorded before readiness was",
        "stored show `unknown — rescore`; `--render-only` does not infer them, so run `--rescore` after",
        "reviewing findings to replace the latest legacy state with current readiness. Rescoring updates",
        "the currently saved audit output and appends a new history entry; older rows remain historical",
        "and stay `unknown` when they predate readiness recording.",
        "",
        "Legacy false alarms on fixed code count findings on specimens with their `fixed.patch` applied",
        "(every planted defect repaired) that no ruling marks as real, shown as false alarms / specimens",
        "covered. The raw-kind decomposition counts only non-real `verification_violations` as code-evidence",
        "false alarms. Other kinds are counted and displayed by raw kind without collapsing them into one",
        "semantic class; they remain in the legacy total when no ruling marks them real.",
    ]
    return "\n".join(lines)


def readme_block_top(history: dict) -> str:
    runs = history.get("runs") or []
    lines = [
        "### Specimen benchmark",
        "",
        "An executable corpus of deliberately broken Python/TypeScript/Go/Rust/Solidity "
        "apps with ground-truth defects, scored with `mumei-agent audit`. It includes "
        "defect classes the tools don't detect yet, so the score is expected to rise over time.",
        "",
        "![Detection by language](specimens/scoreboard/by_language.svg)",
        "",
    ]
    if not runs:
        lines += ["No benchmark runs yet — the chart fills in after the first full audit run.", ""]
    else:
        def _frag(run: dict) -> str:
            t = run["totals"]
            frag = (f"{t['detected']}/{t['total']} detected "
                    f"({pct(t['detected'], t['total'])}), "
                    f"{t['detected'] + t['function_flagged']}/{t['total']} "
                    f"detected or function-flagged")
            fc = run.get("findings")
            if fc and fc.get("total"):
                frag += f", precision {fmt_precision(fc)} of {fc['total']} findings"
            adjudication = entry_adjudication(run)
            if adjudication["state"] == "incomplete":
                frag += f", adjudication {fmt_adjudication(run)}"
            fx = run.get("fixed")
            if fx:
                frag += (f", {fx['false_alarms']} legacy false alarms on fixed code "
                         f"({fixed_kind_breakdown(fx)}; {fx['specimens']} specimens)")
            return frag

        modes = latest_by_mode(runs)
        lines += ["Latest committed baseline:", ""]
        for mode in (False, True):
            run = modes[mode]
            if run is None:
                lines.append(f"- {_MODE_LABEL[mode]}: not run yet")
                continue
            date = (run.get("generated_at") or "")[:10] or "unknown date"
            agent = str(run.get("mumei_agent_commit") or "?")[:7]
            core = str(run.get("mumei_commit") or "?")[:7]
            label = _MODE_LABEL[mode]
            if mode and run.get("llm_model"):
                label += f" (`{run['llm_model']}`)"
            lines.append(f"- {label} — {date}, mumei-agent `{agent}`, mumei `{core}`: {_frag(run)}")
        lines += ["", "Exploratory reruns are not folded into this baseline until finding adjudication is current.", ""]
    lines += [f"Details and history: [specimens/README.md#scoreboard]"
              f"({github_blob_url('specimens/README.md', 'scoreboard')})."]
    return "\n".join(lines)


def update_scoreboard_block(readme_path: Path, block: str) -> None:
    text = readme_path.read_text(encoding="utf-8")
    if SCOREBOARD_START not in text or SCOREBOARD_END not in text:
        raise SystemExit(f"{readme_path}: missing {SCOREBOARD_START} / {SCOREBOARD_END} markers")
    pre, rest = text.split(SCOREBOARD_START, 1)
    _, post = rest.split(SCOREBOARD_END, 1)
    readme_path.write_text(
        pre + SCOREBOARD_START + "\n" + block.rstrip() + "\n" + SCOREBOARD_END + post,
        encoding="utf-8",
    )


def render_scoreboard(scoreboard_dir: Path, specimens_readme: Path, top_readme: Path) -> dict:
    """Render history.svg / by_language.svg and rewrite both README blocks."""
    history = load_history(scoreboard_dir / "history.json")
    modes = latest_by_mode(history.get("runs") or [])
    scoreboard_dir.mkdir(parents=True, exist_ok=True)
    (scoreboard_dir / "by_language.svg").write_text(svg_by_language(modes), encoding="utf-8")
    (scoreboard_dir / "history.svg").write_text(svg_history(history.get("runs") or []),
                                                encoding="utf-8")
    update_scoreboard_block(specimens_readme, readme_block_specimens(history))
    update_scoreboard_block(top_readme, readme_block_top(history))
    return history


def discover(root: Path) -> list[Path]:
    return sorted(p.parent for p in root.glob("*/*/DEFECTS.json"))


def agent_supports_llm_provenance_schema(agent_repo: Path, schema_version: int) -> bool:
    """Whether an agent checkout exposes the requested provenance capture schema."""
    audit_py = agent_repo / "agent" / "audit.py"
    validator = agent_repo / "agent" / "llm_provenance.py"
    if not audit_py.is_file() or not validator.is_file():
        return False
    if type(schema_version) is not int or schema_version not in LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION:
        return False
    audit_text = audit_py.read_text(encoding="utf-8")
    validator_text = validator.read_text(encoding="utf-8")
    base = '"--llm-provenance-output"' in audit_text and "def validate_jsonl_bytes" in validator_text
    if schema_version == 1:
        return base
    if schema_version == 2:
        return (base and '"--llm-provenance-schema-version"' in audit_text
                and "mumei-agent.llm-provenance/v2" in validator_text)
    return False


def _track_explicit_value_action():
    class TrackExplicitValue(argparse.Action):
        def __call__(self, parser, namespace, values, option_string=None):
            setattr(namespace, self.dest, values)
            setattr(namespace, f"_{self.dest}_explicit", True)

    return TrackExplicitValue


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("specimens", nargs="*", help="specimen dirs (default: all)")
    parser.add_argument("--mumei-agent-repo", default=str(REPO_ROOT.parent / "mumei-agent"))
    parser.add_argument("--mumei-repo", default=str(REPO_ROOT.parent / "mumei"))
    parser.add_argument("--mumei-bin", default=os.environ.get("MUMEI_BIN"))
    parser.add_argument("--timeout", type=int, default=900, help="per-audit timeout in seconds")
    parser.add_argument("--summary", default=str(SPECIMENS_ROOT / "AUDIT_SUMMARY.md"))
    parser.add_argument("--scoreboard-dir", default=str(SPECIMENS_ROOT / "scoreboard"))
    parser.add_argument("--specimens-readme", default=str(SPECIMENS_ROOT / "README.md"))
    parser.add_argument("--top-readme", default=str(REPO_ROOT / "README.md"))
    parser.add_argument("--with-llm", action="store_true",
                        help="explicitly opt in to an LLM-backed audit run. Without this flag "
                             "the audit subprocess never sees a provider key (LLM_API_KEY and "
                             "OPENAI_API_KEY are blanked in the child environment), enforcing "
                             "the corpus rule that LLM audits never run unasked")
    parser.add_argument("--llm-provenance", action="store_true",
                        help="with --with-llm, write mumei-agent LLM provenance JSONL sidecars "
                             "for the JSON and markdown audit invocations and digest-bind them "
                             "in coverage.json; operational provenance only, never correctness evidence")
    parser.add_argument("--llm-provenance-schema-version", action=_track_explicit_value_action(),
                        type=int, choices=[1, 2], default=1,
                        help="with --llm-provenance, mumei-agent provenance schema version to record "
                             "(default: 1); version 2 adds request-ID capture-state/source attribution")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--render-only", action="store_true",
                      help="re-render scoreboard SVGs and README blocks from history.json "
                           "without running any audits")
    mode.add_argument("--rescore", action="store_true",
                      help="re-score the committed audit/audit.json files with the current "
                           "adjudications.json and record the result, without running any audits")
    return parser


def summary_path(base: Path, llm: bool) -> Path:
    """AUDIT_SUMMARY.md for the no-LLM audit, AUDIT_SUMMARY_WITH_LLM.md next to
    it for the with-LLM audit, so one mode never overwrites the other."""
    return base.with_name(f"{base.stem}_WITH_LLM{base.suffix}") if llm else base


def finish_run(coverages: list[dict], meta: dict, finding_reviews: list[dict],
               args: argparse.Namespace, staleness_coverages: list[dict] | None = None) -> None:
    if staleness_coverages is None:
        staleness_coverages = coverages + load_complementary_coverages(coverages, entry_llm(meta))
    stale = stale_reviews(staleness_coverages, finding_reviews)
    for r in stale:
        print(f"warning: stale finding review (matched nothing): {r['specimen']}/{r['file']}: "
              f"{r['finding_contains'][:80]!r}", file=sys.stderr)
    write_summary(coverages, meta, summary_path(Path(args.summary), entry_llm(meta)), stale)
    scoreboard_dir = Path(args.scoreboard_dir)
    record_run(scoreboard_dir / "history.json",
               history_entry(coverages, meta, corpus_info(SPECIMENS_ROOT),
                             scoring_hash(SPECIMENS_ROOT), len(stale)))
    render_scoreboard(scoreboard_dir, Path(args.specimens_readme), Path(args.top_readme))


def _print_coverage(cov: dict) -> None:
    c = cov["counts"]
    fc = cov.get("finding_counts") or {}
    line = (f"{cov['specimen']}: {c['detected']}/{c['total']} detected, {c['function_flagged']} function-flagged, "
            f"{c['missed']} missed, {len(cov['unmatched_findings'])} unmatched, "
            f"{fc.get('total', 0)} findings ({fc.get('unreviewed', 0)} unreviewed)")
    fx = cov.get("fixed")
    if fx:
        line += (f"; fixed: {fx['false_alarms']} false alarms, "
                 f"{len(fx['still_reported'])} still reported")
    print(line)


def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    schema_version_explicit = getattr(args, "_llm_provenance_schema_version_explicit", False)
    if args.llm_provenance and not args.with_llm:
        parser.error("--llm-provenance requires --with-llm")
    if schema_version_explicit and not args.llm_provenance:
        parser.error("--llm-provenance-schema-version requires --llm-provenance")
    if args.llm_provenance and (args.render_only or args.rescore):
        parser.error("--llm-provenance only applies to a new audit run")

    if args.render_only:
        render_scoreboard(Path(args.scoreboard_dir), Path(args.specimens_readme),
                          Path(args.top_readme))
        return 0

    adjudications = load_adjudications(SPECIMENS_ROOT)
    finding_reviews = load_finding_reviews(SPECIMENS_ROOT)

    if args.rescore:
        if args.specimens:
            parser.error("--rescore re-scores the whole corpus; do not pass specimen dirs")
        dirs = discover(SPECIMENS_ROOT)
        rescored = []
        for llm in (False, True):
            have = [(audit_dir(d, llm) / "coverage.json").is_file() for d in dirs]
            if llm and not any(have):
                continue
            if llm and not all(have):
                raise SystemExit("--rescore: with-LLM audit output exists for only some specimens; "
                                 "run a full with-LLM audit first")
            coverages = [rescore_specimen(d, adjudications, finding_reviews, llm,
                                          Path(args.mumei_agent_repo).resolve()) for d in dirs]
            metas = {json.dumps(cov["meta"], sort_keys=True) for cov in coverages}
            if len(metas) != 1:
                raise SystemExit("--rescore: audit outputs come from different runs; "
                                 "run a full audit first")
            rescored.append(coverages)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        all_rescored = [cov for mode_coverages in rescored for cov in mode_coverages]
        for coverages in rescored:
            for d, cov in zip(dirs, coverages):
                write_coverage(d, cov)
            for cov in coverages:
                _print_coverage(cov)
            run_meta = dict(coverages[0]["meta"], rescored_at=stamp)
            previous_runs = load_history(Path(args.scoreboard_dir) / "history.json").get("runs") or []
            mode = entry_llm(coverages[0]["meta"])
            for stat, value in prior_run_stats(previous_runs, mode, run_meta.get("generated_at")).items():
                if stat not in run_meta:
                    run_meta[stat] = value
            capture_version = llm_provenance_schema_version_for_capture_schema(
                run_meta.get("llm_provenance_capture_schema")) or 1
            run_meta["command"] = audit_command_description(
                bool(run_meta.get("llm_provenance_capture")), capture_version)
            finish_run(coverages, run_meta,
                       finding_reviews, args, staleness_coverages=all_rescored)
        return 0

    agent_repo = Path(args.mumei_agent_repo).resolve()
    mumei_repo = Path(args.mumei_repo).resolve()
    mumei_bin = args.mumei_bin or str(mumei_repo / "target" / "debug" / "mumei")
    try:
        version = subprocess.run([mumei_bin, "--version"], capture_output=True, text=True).stdout.strip()
    except OSError as exc:
        raise SystemExit(f"cannot run mumei binary {mumei_bin}: {exc}")
    meta = {
        "mumei_agent_commit": git_rev(agent_repo),
        "mumei_commit": git_rev(mumei_repo),
        "mumei_version": version,
        "llm_configured": bool(args.with_llm) and llm_configured(agent_repo),
        "llm_opt_in": bool(args.with_llm),
        "command": audit_command_description(bool(args.llm_provenance), args.llm_provenance_schema_version),
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    if args.llm_provenance:
        if not agent_supports_llm_provenance_schema(agent_repo, args.llm_provenance_schema_version):
            raise SystemExit(f"{agent_repo}: mumei-agent lacks LLM provenance schema "
                             f"v{args.llm_provenance_schema_version} support; refusing the audit run")
        meta["llm_provenance_capture"] = True
        meta["llm_provenance_capture_schema"] = LLM_PROVENANCE_CAPTURE_SCHEMA_BY_VERSION[
            args.llm_provenance_schema_version]
    if args.with_llm and not llm_configured(agent_repo):
        raise SystemExit("--with-llm passed but no provider key is configured "
                         "(LLM_API_KEY/OPENAI_API_KEY empty in the environment and the agent "
                         "repo's .env); refusing to record a no-LLM run in the with-LLM lane")
    if meta["llm_configured"]:
        meta.update(llm_settings(agent_repo))
    dirs = [Path(d).resolve() for d in args.specimens] or discover(SPECIMENS_ROOT)
    spent_before = openrouter_usage(agent_repo) if meta["llm_configured"] else None
    started = time.monotonic()
    coverages = []
    for d in dirs:
        cov = audit_specimen(d, agent_repo, mumei_bin, args.timeout, meta, adjudications,
                             finding_reviews, llm_provenance=args.llm_provenance,
                             llm_provenance_schema_version=args.llm_provenance_schema_version)
        _print_coverage(cov)
        coverages.append(cov)
    if not args.specimens:
        run_meta = dict(meta, audit_seconds=round(time.monotonic() - started, 1))
        spent_after = openrouter_usage(agent_repo) if spent_before is not None else None
        if spent_after is not None:
            run_meta["llm_cost_usd"] = round(max(spent_after - spent_before, 0.0), 6)
        finish_run(coverages, run_meta, finding_reviews, args)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
