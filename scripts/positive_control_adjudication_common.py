#!/usr/bin/env python3
"""Target-independent mechanics for positive-control adjudication workflows.

Every function here is parameterized by a target configuration object so the
security-relevant validation logic exists exactly once across positive-control
targets. Per-target modules supply their own schema literals, cohort
identifiers, evidence roots, boundary texts, and input-file layouts through
the config; this module never hard-codes a target and never manufactures
human judgment.

Boundary: packet generation, schema validation, and closeout reporting are
operational evidence-handling only. They do not establish detection success,
defect truth, exploitability, correctness, adequacy, or production acceptance.
"""

from __future__ import annotations

import datetime
import hashlib
import math
import json
import os
import re
from collections import Counter
from pathlib import Path
from typing import Any

DECISION_VOCABULARY = frozenset(
    {
        "pending",
        "positive_control_true_positive",
        "positive_control_candidate_refuted",
        "unrelated_true_defect",
        "false_positive",
    }
)
CANDIDATE_DECISIONS = frozenset({"positive_control_true_positive", "positive_control_candidate_refuted"})
NON_CANDIDATE_DECISIONS = frozenset({"unrelated_true_defect", "false_positive"})
REQUIRED_SCOPE_BUCKETS = frozenset({"unadjudicated_machine_finding", "positive_control_candidate_unconfirmed"})

FORBIDDEN_ADJUDICATOR_TOKENS = frozenset(
    {"ai", "auto", "bot", "claude", "devin", "gpt", "llm", "machine", "model", "synthetic"}
)
# Tokens of length >= 3 are also rejected as *substrings* of any alphanumeric word in the
# identifier, so compound forms like "automated-reviewer" or "automation-botnet" fail
# closed rather than slipping through word-boundary tokenization. Short ambiguous tokens
# ("ai") stay exact-word-only to avoid rejecting ordinary pseudonyms. This is a strict
# pseudonym hygiene rule, not semantic verification of humanity.
FORBIDDEN_ADJUDICATOR_SUBSTRINGS = frozenset(
    {
        "agent",
        "auto",
        "automated",
        "automation",
        "bot",
        "claude",
        "copilot",
        "devin",
        "gpt",
        "llm",
        "machine",
        "model",
        "robot",
        "synthetic",
    }
)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
ISO_UTC_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?Z$")

TEMPLATE_ROW_KEYS = {"row_id", "run_id", "finding_index", "fingerprint", "decision", "rationale", "source_lines"}
INDEPENDENCE_KEYS = {
    "not_machine_output_producer",
    "not_target_selector",
    "not_audit_implementation_author",
}

SNIPPET_CONTEXT_LINES = 3


class TargetConfig:
    """Immutable target parameter bundle for the shared adjudication mechanics.

    `input_rel_paths` is a tuple of `(run_side, artifact_relative_path)` pairs
    in fixed order; `amendment_doc` is the target's amendment document reference
    or None for targets whose template shape omits the amendment key (the
    per-target template top-level key set is decided by the target module —
    this config only carries the values).
    """

    def __init__(
        self,
        *,
        schema_packet: str,
        schema_adjudication: str,
        cohort: str,
        amendment_doc: str | None,
        run_ids: tuple[str, ...],
        vulnerable_run_id: str,
        input_rel_paths: tuple[tuple[str, str], ...],
        packet_boundary: str,
        adjudication_boundary: str,
    ):
        self.schema_packet = schema_packet
        self.schema_adjudication = schema_adjudication
        self.cohort = cohort
        self.amendment_doc = amendment_doc
        self.run_ids = run_ids
        self.vulnerable_run_id = vulnerable_run_id
        self.input_rel_paths = input_rel_paths
        self.packet_boundary = packet_boundary
        self.adjudication_boundary = adjudication_boundary

    def run_side(self, run_id: str) -> str:
        return "vulnerable" if run_id == self.vulnerable_run_id else "patched"


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def valid_iso_utc_timestamp(value: Any) -> bool:
    """Strict ISO-8601 UTC timestamp validation: shape plus real calendar date/time.

    The regex alone accepts impossible values like ``2026-99-99T99:99:99Z``; the
    calendar parse rejects those fail-closed.
    """
    if not isinstance(value, str) or not ISO_UTC_RE.match(value):
        return False
    try:
        datetime.datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return True


def path_has_symlink_component(path: Path) -> bool:
    """True when any existing component of the path as written is a symlink."""
    current = Path(path)
    while True:
        if current.is_symlink():
            return True
        parent = current.parent
        if parent == current:
            return False
        current = parent


def output_containment_problems(output_path: Path, evidence_root: Path) -> list[str]:
    """Fail-closed containment checks for generated-output paths.

    Generated artifacts must never land inside the closed evidence root, never
    contain it, and never traverse a symlink path component (which could smuggle
    writes into the root or overwrite machine artifacts through aliasing).
    """
    problems: list[str] = []
    if path_has_symlink_component(output_path):
        problems.append(f"output path has a symlink component: {output_path}")
    out_real = Path(os.path.realpath(output_path))
    root_real = Path(os.path.realpath(evidence_root))
    if out_real == root_real or root_real in out_real.parents:
        problems.append(f"output path is inside the closed evidence root: {output_path}")
    elif out_real in root_real.parents:
        problems.append(f"output path contains the closed evidence root: {output_path}")
    return problems


def canonical_bytes(doc: Any) -> bytes:
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def strict_object(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate object key {key!r}")
        out[key] = value
    return out


def strict_loads(raw: bytes) -> Any:
    def reject_constant(value):
        raise ValueError(f"non-finite JSON constant {value!r}")

    def strict_float(value):
        result = float(value)
        if not math.isfinite(result):
            raise ValueError(f"numeric literal overflows to non-finite: {value!r}")
        return result

    return json.loads(
        raw.decode("utf-8"),
        object_pairs_hook=strict_object,
        parse_constant=reject_constant,
        parse_float=strict_float,
    )


def strict_load(path: Path) -> Any:
    return strict_loads(path.read_bytes())


def evidence_paths(config: TargetConfig, evidence_root: Path) -> dict[str, Path]:
    return {
        "target_manifest": evidence_root / "target_manifest.json",
        "run_manifest": evidence_root / "run_manifest.json",
        "triage_verdicts": evidence_root / "triage_verdicts.json",
        "audit_vulnerable": evidence_root / f"{config.vulnerable_run_id}.audit.json",
        "audit_patched": evidence_root / f"{config.run_ids[1]}.audit.json",
    }


def pinned_input_read_problems(path: Path) -> list[str]:
    """Fail-closed containment for pinned input reads: no symlink component
    anywhere in the path (a byte-identical victim behind a symlink is still
    untrusted producer output), and the target must be a regular file."""
    problems: list[str] = []
    if path_has_symlink_component(path):
        problems.append(f"pinned input path has a symlink component: {path}")
    elif not path.is_file():
        problems.append(f"pinned input is not a regular file: {path}")
    return problems


class InputPermissionError(ValueError):
    """An input could not be inspected or read because access was denied."""


def _read_input_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except PermissionError as exc:
        raise InputPermissionError(f"input unreadable: {path}: {exc.strerror or exc}") from exc


def read_pinned_input_bytes(path: Path) -> bytes:
    try:
        problems = pinned_input_read_problems(path)
    except PermissionError as exc:
        raise InputPermissionError(f"pinned input unreadable: {path}: {exc.strerror or exc}") from exc
    if problems:
        raise ValueError("pinned input containment violation: " + "; ".join(problems))
    return _read_input_bytes(path)


def strict_load_pinned(path: Path) -> Any:
    """Strict JSON load of a closed pinned artifact through the zero-read
    containment closure: symlink components and non-regular targets are
    rejected before the file is ever opened, so a symlinked artifact is never
    followed even when its victim bytes would parse cleanly."""
    return strict_loads(read_pinned_input_bytes(path))


def sha256_pinned_file(path: Path) -> str:
    """SHA-256 of a closed pinned artifact read through the zero-read closure."""
    return sha256_bytes(read_pinned_input_bytes(path))


def target_manifest_shape_problems(manifest: Any) -> list[str]:
    """Fail-closed shape validation of the pinned target manifest: wrong-shape
    but valid-JSON evidence (null/list/`{}`) is a controlled validation problem,
    never an uncaught AttributeError and never a vacuous zero-pin pass."""
    if not isinstance(manifest, dict):
        return ["pinned target manifest is not a JSON object"]
    targets = manifest.get("targets")
    if not isinstance(targets, list) or not targets:
        return ["pinned target manifest targets is not a non-empty array"]
    problems: list[str] = []
    for index, target in enumerate(targets):
        if not isinstance(target, dict):
            problems.append(f"pinned target manifest target {index} is not an object")
            continue
        if not isinstance(target.get("run_id"), str):
            problems.append(f"pinned target manifest target {index} run_id is not a string")
        files = target.get("files")
        if not isinstance(files, list) or not files:
            problems.append(f"pinned target manifest target {index} files is not a non-empty array")
            continue
        for file_index, entry in enumerate(files):
            if not isinstance(entry, dict):
                problems.append(f"pinned target manifest target {index} file {file_index} is not an object")
                continue
            if not isinstance(entry.get("path"), str) or not entry.get("path"):
                problems.append(f"pinned target manifest target {index} file {file_index} path is not a non-empty string")
            sha = entry.get("sha256")
            if not isinstance(sha, str) or not SHA256_RE.match(sha):
                problems.append(f"pinned target manifest target {index} file {file_index} sha256 is not a 64-hex string")
            byte_count = entry.get("bytes")
            if type(byte_count) is not int or byte_count < 0:
                problems.append(f"pinned target manifest target {index} file {file_index} bytes is not a non-negative integer")
    return problems


def audit_shape_problems(audit: Any, label: str) -> list[str]:
    """Fail-closed shape validation of a pinned audit artifact."""
    if not isinstance(audit, dict):
        return [f"pinned audit {label} is not a JSON object"]
    findings = audit.get("findings")
    if not isinstance(findings, list):
        return [f"pinned audit {label} findings is not an array"]
    problems: list[str] = []
    for index, finding in enumerate(findings):
        if not isinstance(finding, dict):
            problems.append(f"pinned audit {label} finding {index} is not an object")
    return problems


def triage_shape_problems(triage: Any) -> list[str]:
    """Fail-closed shape validation of the pinned triage verdicts artifact."""
    if not isinstance(triage, dict):
        return ["pinned triage verdicts is not a JSON object"]
    problems: list[str] = []
    rows = triage.get("rows")
    if not isinstance(rows, list):
        problems.append("pinned triage verdicts rows is not an array")
        return problems
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            problems.append(f"pinned triage verdicts row {index} is not an object")
            continue
        if not isinstance(row.get("run_id"), str):
            problems.append(f"pinned triage verdicts row {index} run_id is not a string")
        if type(row.get("finding_index")) is not int:
            problems.append(f"pinned triage verdicts row {index} finding_index is not an integer")
        fingerprint = row.get("fingerprint")
        if not isinstance(fingerprint, str) or not SHA256_RE.match(fingerprint):
            problems.append(f"pinned triage verdicts row {index} fingerprint is not a 64-hex string")
        if not isinstance(row.get("bucket"), str):
            problems.append(f"pinned triage verdicts row {index} bucket is not a string")
        if type(row.get("candidate_match")) is not bool:
            problems.append(f"pinned triage verdicts row {index} candidate_match is not a boolean")
    return problems


def verify_input_pins(config: TargetConfig, evidence_root: Path) -> list[str]:
    """Fail-closed check of pinned input bytes against the pre-registered target manifest.

    Packet generation must never derive reviewer material from bytes that differ
    from the pre-registered input pins.
    """
    problems: list[str] = []
    manifest = strict_load_pinned(evidence_root / "target_manifest.json")
    shape_problems = target_manifest_shape_problems(manifest)
    if shape_problems:
        return shape_problems
    targets = manifest["targets"]
    run_counts = Counter(target["run_id"] for target in targets)
    manifest_run_ids = set(run_counts)
    expected_run_ids = set(config.run_ids)
    if manifest_run_ids != expected_run_ids:
        problems.append(
            "pinned target manifest run set differs from the pre-registered runs: "
            f"missing {sorted(expected_run_ids - manifest_run_ids)} unexpected {sorted(manifest_run_ids - expected_run_ids)}"
        )
    duplicate_runs = sorted(run_id for run_id, count in run_counts.items() if count > 1)
    if duplicate_runs:
        problems.append(f"pinned target manifest carries duplicate run targets: {duplicate_runs}")
    if problems:
        return problems
    expected_by_side: dict[str, set[str]] = {}
    for side, rel in config.input_rel_paths:
        prefix = f"inputs/{side}/"
        if rel.startswith(prefix):
            expected_by_side.setdefault(side, set()).add(rel[len(prefix):])
    for target in targets:
        run_id = target["run_id"]
        run_side = config.run_side(run_id)
        expected_files = expected_by_side.get(run_side, set())
        file_counts = Counter(entry["path"] for entry in target["files"])
        pinned_files = set(file_counts)
        missing = sorted(expected_files - pinned_files)
        extra = sorted(pinned_files - expected_files)
        if missing:
            problems.append(f"pinned target manifest target {run_id} omits pre-registered pin entries: {missing}")
        if extra:
            problems.append(f"pinned target manifest target {run_id} carries unexpected pin entries: {extra}")
        duplicate_files = sorted(path for path, count in file_counts.items() if count > 1)
        if duplicate_files:
            problems.append(f"pinned target manifest target {run_id} carries duplicate pin entries: {duplicate_files}")
        if missing or extra or duplicate_files:
            continue
        for entry in target["files"]:
            rel = f"inputs/{run_side}/" + str(entry["path"])
            path = evidence_root / rel
            try:
                if not path.is_file():
                    problems.append(f"pinned input missing: {rel}")
                    continue
                closure = pinned_input_read_problems(path)
            except PermissionError as exc:
                raise InputPermissionError(f"pinned input unreadable: {path}: {exc.strerror or exc}") from exc
            if closure:
                problems.extend(closure)
                continue
            raw = _read_input_bytes(path)
            if sha256_bytes(raw) != entry.get("sha256") or len(raw) != entry.get("bytes"):
                problems.append(f"pinned input bytes differ from the pre-registered target manifest: {rel}")
    return problems


def input_file_rows(config: TargetConfig, evidence_root: Path) -> list[dict[str, Any]]:
    """Pinned input files in fixed order, with digest and decoded text."""
    rows = []
    for run_side, rel in config.input_rel_paths:
        path = evidence_root / rel
        raw = read_pinned_input_bytes(path)
        rows.append(
            {
                "artifact_path": rel,
                "run_side": run_side,
                "sha256": sha256_bytes(raw),
                "bytes": len(raw),
                "text": raw.decode("utf-8"),
            }
        )
    return rows


def artifact_rel_source_path(config: TargetConfig, source_file: str) -> str | None:
    """Map an absolute producer-side source path back to its artifact-relative pinned input path."""
    normalized = source_file.replace("\\", "/")
    for _run_side, rel in config.input_rel_paths:
        if normalized.endswith(rel):
            return rel
    return None


def snippet_for(text: str, line: int | None) -> dict[str, Any] | None:
    if line is None or not isinstance(line, int) or line < 1:
        return None
    lines = text.splitlines()
    if line > len(lines):
        return None
    start = max(1, line - SNIPPET_CONTEXT_LINES)
    end = min(len(lines), line + SNIPPET_CONTEXT_LINES)
    return {
        "start_line": start,
        "end_line": end,
        "lines": lines[start - 1 : end],
    }


def adjudication_scope(bucket: str, candidate_match: bool) -> str:
    if candidate_match or bucket in REQUIRED_SCOPE_BUCKETS:
        return "required"
    return "optional"


def derive_packet_rows(config: TargetConfig, evidence_root: Path) -> list[dict[str, Any]]:
    """Join triage rows to audit findings with fingerprint binding, fail-closed."""
    pin_problems = verify_input_pins(config, evidence_root)
    if pin_problems:
        raise ValueError("pinned input verification failed: " + "; ".join(pin_problems))
    paths = evidence_paths(config, evidence_root)
    triage = strict_load_pinned(paths["triage_verdicts"])
    audits = {
        config.run_ids[0]: strict_load_pinned(paths["audit_vulnerable"]),
        config.run_ids[1]: strict_load_pinned(paths["audit_patched"]),
    }
    shape_problems = triage_shape_problems(triage)
    for run_id, audit in audits.items():
        shape_problems.extend(audit_shape_problems(audit, run_id))
    if shape_problems:
        raise ValueError("pinned evidence shape invalid: " + "; ".join(shape_problems[:10]))
    inputs = {row["artifact_path"]: row for row in input_file_rows(config, evidence_root)}

    rows = []
    seen = set()
    for triage_row in triage["rows"]:
        run_id = triage_row["run_id"]
        finding_index = triage_row["finding_index"]
        if run_id not in audits:
            raise ValueError(f"triage row references unknown run {run_id!r}")
        findings = audits[run_id].get("findings") or []
        if type(finding_index) is not int or finding_index < 0 or finding_index >= len(findings):
            raise ValueError(f"triage row finding_index {finding_index} out of range for {run_id}")
        finding = findings[finding_index]
        if finding.get("fingerprint") != triage_row["fingerprint"]:
            raise ValueError(
                f"fingerprint mismatch for {run_id} finding {finding_index}: "
                "triage row does not bind the pinned audit finding"
            )
        row_id = f"{run_id}/{finding_index}"
        if row_id in seen:
            raise ValueError(f"duplicate triage row id {row_id}")
        seen.add(row_id)

        rel = artifact_rel_source_path(config, str(finding.get("source_file") or ""))
        input_row = inputs.get(rel) if rel else None
        line = finding.get("line")
        snippet = snippet_for(input_row["text"], line) if input_row else None

        rows.append(
            {
                "row_id": row_id,
                "run_id": run_id,
                "run_side": config.run_side(run_id),
                "finding_index": finding_index,
                "fingerprint": triage_row["fingerprint"],
                "file_artifact_path": rel,
                "input_file_sha256": input_row["sha256"] if input_row else None,
                "function": None,
                "function_note": "machine findings do not bind a function identifier; the message text is the only machine-supplied locator beyond file/line",
                "line": line if isinstance(line, int) else None,
                "source_snippet": snippet,
                "category": finding.get("category"),
                "severity": finding.get("severity"),
                "confidence": finding.get("confidence"),
                "evidence_tier": finding.get("evidence_tier"),
                "verification_basis": finding.get("verification_basis"),
                "machine_triage_bucket": finding.get("triage_bucket"),
                "bucket": triage_row["bucket"],
                "candidate_match": bool(triage_row["candidate_match"]),
                "adjudication_scope": adjudication_scope(triage_row["bucket"], bool(triage_row["candidate_match"])),
                "message": finding.get("message"),
            }
        )
    return rows


def build_packet(config: TargetConfig, evidence_root: Path) -> dict[str, Any]:
    paths = evidence_paths(config, evidence_root)
    rows = derive_packet_rows(config, evidence_root)
    required = [row["row_id"] for row in rows if row["adjudication_scope"] == "required"]
    optional = [row["row_id"] for row in rows if row["adjudication_scope"] == "optional"]
    return {
        "schema": config.schema_packet,
        "cohort": config.cohort,
        "generated_from": {
            "target_manifest_sha256": sha256_pinned_file(paths["target_manifest"]),
            "run_manifest_sha256": sha256_pinned_file(paths["run_manifest"]),
            "triage_verdicts_sha256": sha256_pinned_file(paths["triage_verdicts"]),
            "audit_json_sha256": {
                config.run_ids[0]: sha256_pinned_file(paths["audit_vulnerable"]),
                config.run_ids[1]: sha256_pinned_file(paths["audit_patched"]),
            },
        },
        "boundary": config.packet_boundary,
        "adjudication_protocol": {
            **({"amendment": config.amendment_doc} if config.amendment_doc is not None else {}),
            "independence_requirements": [
                "the adjudicator is a real human, never an automated reviewer, LLM-simulated identity, producer self-review, rehearsal verdict, or synthetic verdict sheet",
                "the adjudicator did not produce the machine output",
                "the adjudicator did not select the target",
                "the adjudicator did not author the pinned audit implementation",
            ],
            "method": "inspect the pinned source bytes and finding text; record per-finding rationale tied to pinned source lines; never edit raw audit outputs",
            "machine_findings_visible": True,
        },
        "scope": {
            "required_row_ids": required,
            "optional_row_ids": optional,
            "explanation": (
                "required rows are unadjudicated machine findings and any positive-control candidates: "
                "the pre-registered noise endpoint and any detection endpoint cannot advance without "
                "independent human adjudication of these rows. optional rows are deterministic operational "
                "classifications (unsupported_or_inconclusive, environment_or_budget_failure); reviewing them "
                "is permitted but not required for any endpoint, and their pre-registered operational bucket "
                "is not a truth claim. There is no requirement to adjudicate every row."
            ),
        },
        "rows": rows,
        "source_files": [
            {k: row[k] for k in ("artifact_path", "run_side", "sha256", "bytes", "text")}
            for row in input_file_rows(config, evidence_root)
        ],
    }


def build_empty_template(config: TargetConfig, evidence_root: Path) -> dict[str, Any]:
    """Empty adjudication artifact: every row pending, no adjudicator, no verdicts."""
    paths = evidence_paths(config, evidence_root)
    rows = derive_packet_rows(config, evidence_root)
    return {
        "schema": config.schema_adjudication,
        "cohort": config.cohort,
        **({"amendment": config.amendment_doc} if config.amendment_doc is not None else {}),
        "target_manifest_sha256": sha256_pinned_file(paths["target_manifest"]),
        "triage_verdicts_sha256": sha256_pinned_file(paths["triage_verdicts"]),
        "adjudicator": None,
        "adjudicated_at_utc": None,
        "independence_declarations": {
            "not_machine_output_producer": None,
            "not_target_selector": None,
            "not_audit_implementation_author": None,
        },
        "conflict_of_interest": None,
        "boundary": config.adjudication_boundary,
        "rows": [
            {
                "row_id": row["row_id"],
                "run_id": row["run_id"],
                "finding_index": row["finding_index"],
                "fingerprint": row["fingerprint"],
                "decision": "pending",
                "rationale": "",
                "source_lines": [],
            }
            for row in rows
        ],
    }


def adjudicator_is_automated(adjudicator: str) -> bool:
    lowered = adjudicator.casefold()
    words = [word for word in re.split(r"[^a-z0-9]+", lowered) if word]
    for word in words:
        if word in FORBIDDEN_ADJUDICATOR_TOKENS:
            return True
        if any(token in word for token in FORBIDDEN_ADJUDICATOR_SUBSTRINGS):
            return True
    return False


def validate_adjudication_document(
    config: TargetConfig, template_top_keys: set[str], doc: Any, evidence_root: Path
) -> list[str]:
    """Strict fail-closed validation of an adjudication artifact against pinned evidence.

    Returns a list of problems; empty means valid. Validity means schema/shape/binding
    soundness only — never that any human verdict is true. `template_top_keys` is the
    per-target exact top-level key set (targets without an amendment document pass a
    set without the `amendment` key — a target whose preregistration is
    self-contained omits the key per target rather than mislabeling one).
    """
    problems: list[str] = []

    if not isinstance(doc, dict):
        return ["adjudication artifact is not a JSON object"]

    keys = set(doc)
    if keys != template_top_keys:
        problems.append(f"top-level key set mismatch: extra {sorted(keys - template_top_keys)} missing {sorted(template_top_keys - keys)}")
        return problems

    if doc["schema"] != config.schema_adjudication:
        problems.append("schema mismatch")
    if doc["cohort"] != config.cohort:
        problems.append("cohort mismatch")
    if doc["boundary"] != config.adjudication_boundary:
        problems.append("boundary text mismatch")
    if "amendment" in template_top_keys and doc["amendment"] != config.amendment_doc:
        problems.append("amendment reference mismatch")

    paths = evidence_paths(config, evidence_root)
    expected_target = sha256_pinned_file(paths["target_manifest"])
    expected_triage = sha256_pinned_file(paths["triage_verdicts"])
    if doc["target_manifest_sha256"] != expected_target:
        problems.append("target_manifest_sha256 does not match the pinned evidence bytes")
    if doc["triage_verdicts_sha256"] != expected_triage:
        problems.append("triage_verdicts_sha256 does not match the pinned evidence bytes")

    if not isinstance(doc["independence_declarations"], dict) or set(doc["independence_declarations"]) != INDEPENDENCE_KEYS:
        problems.append("independence_declarations key set mismatch")

    rows = doc["rows"]
    if not isinstance(rows, list):
        problems.append("rows is not an array")
        return problems

    evidence_rows = derive_packet_rows(config, evidence_root)
    expected_rows = {row["row_id"]: row for row in evidence_rows}
    line_counts = {
        row["artifact_path"]: len(row["text"].splitlines())
        for row in input_file_rows(config, evidence_root)
    }
    seen_ids = set()
    any_decided = False
    row_problems = False
    for row in rows:
        if not isinstance(row, dict):
            problems.append("row is not an object")
            row_problems = True
            continue
        if set(row) != TEMPLATE_ROW_KEYS:
            problems.append(f"row key set mismatch for {row.get('row_id')!r}")
            row_problems = True
            continue
        row_id = row["row_id"]
        if not isinstance(row_id, str):
            problems.append(f"row {row_id!r} row_id is not a string")
            continue
        if row_id in seen_ids:
            problems.append(f"duplicate row id {row_id}")
        seen_ids.add(row_id)
        expected = expected_rows.get(row_id)
        if expected is None:
            problems.append(f"row id {row_id} does not bind any pinned machine finding")
            continue
        if not isinstance(row["run_id"], str):
            problems.append(f"row {row_id} run_id is not a string")
        if type(row["finding_index"]) is not int:
            problems.append(f"row {row_id} finding_index is not an integer")
        elif row["run_id"] != expected["run_id"] or row["finding_index"] != expected["finding_index"]:
            problems.append(f"row {row_id} run/index binding mismatch")
        if row["fingerprint"] != expected["fingerprint"]:
            problems.append(f"row {row_id} fingerprint does not match the pinned audit finding")
        rationale_value = row["rationale"]
        if not isinstance(rationale_value, str):
            problems.append(f"row {row_id} rationale is not a string")
        source_lines_value = row["source_lines"]
        if (
            not isinstance(source_lines_value, list)
            or not all(isinstance(item, int) and not isinstance(item, bool) and item >= 1 for item in source_lines_value)
        ):
            problems.append(f"row {row_id} source_lines is not a list of positive integers")
        decision = row["decision"]
        if not isinstance(decision, str):
            problems.append(f"row {row_id} decision is not a string")
            continue
        if decision not in DECISION_VOCABULARY:
            problems.append(f"row {row_id} decision {decision!r} outside the pre-registered vocabulary")
            continue
        if decision in CANDIDATE_DECISIONS and not expected["candidate_match"]:
            problems.append(f"row {row_id} is not a positive-control candidate; candidate decisions are invalid")
        if decision in NON_CANDIDATE_DECISIONS and expected["candidate_match"]:
            problems.append(f"row {row_id} is a positive-control candidate; non-candidate decisions are invalid")
        if decision == "pending":
            continue
        any_decided = True
        if not isinstance(row["rationale"], str) or not row["rationale"].strip():
            problems.append(f"row {row_id} decided without a non-empty rationale")
        source_lines = row["source_lines"]
        if (
            not isinstance(source_lines, list)
            or not source_lines
            or not all(isinstance(item, int) and not isinstance(item, bool) and item >= 1 for item in source_lines)
        ):
            problems.append(f"row {row_id} decided without pinned source line references")
        else:
            rel = expected["file_artifact_path"]
            line_count = line_counts.get(rel) if rel else None
            if line_count is None:
                problems.append(f"row {row_id} decided but its finding does not bind a pinned input file")
            else:
                out_of_range = [item for item in source_lines if item > line_count]
                if out_of_range:
                    problems.append(
                        f"row {row_id} source lines {out_of_range} outside the pinned source file "
                        f"line range 1..{line_count}"
                    )

    if seen_ids != set(expected_rows):
        missing = sorted(set(expected_rows) - seen_ids)
        extra = sorted(seen_ids - set(expected_rows))
        problems.append(f"row set does not match the pinned machine finding rows: missing {missing} extra {extra}")

    if any_decided:
        adjudicator = doc["adjudicator"]
        if not isinstance(adjudicator, str) or not adjudicator.strip():
            problems.append("decided rows require a pseudonymous adjudicator identifier")
        elif adjudicator_is_automated(adjudicator):
            problems.append("adjudicator identifier matches automated-identity tokens; automated verdicts are invalid")
        if not valid_iso_utc_timestamp(doc["adjudicated_at_utc"]):
            problems.append("decided rows require a real calendar ISO-8601 UTC adjudicated_at_utc timestamp")
        declarations = doc["independence_declarations"]
        if isinstance(declarations, dict):
            for key in sorted(INDEPENDENCE_KEYS):
                if declarations.get(key) is not True:
                    problems.append(f"independence declaration {key} is not exactly true")
        coi = doc["conflict_of_interest"]
        if coi is not None and not isinstance(coi, str):
            problems.append("conflict_of_interest must be null or a string")
    else:
        if doc["adjudicator"] is not None:
            problems.append("template has an adjudicator but no decided rows")
        if doc["adjudicated_at_utc"] is not None:
            problems.append("template has a timestamp but no decided rows")

    return problems


def adjudication_completeness(doc: Any, evidence_rows: list[dict[str, Any]]) -> str:
    """Scope-aware completeness classification; never a truth claim.

    ``complete`` means every required-scope row (unadjudicated machine findings
    and any positive-control candidates) carries a non-pending decision. Rows in
    optional operational scope never block completeness.
    """
    rows = doc.get("rows") or []
    if all(row.get("decision") == "pending" for row in rows):
        return "pending_independent_human"
    decisions = {row.get("row_id"): row.get("decision") for row in rows}
    required_ids = [row["row_id"] for row in evidence_rows if row["adjudication_scope"] == "required"]
    if all(decisions.get(row_id) not in (None, "pending") for row_id in required_ids):
        return "complete"
    return "partial"
