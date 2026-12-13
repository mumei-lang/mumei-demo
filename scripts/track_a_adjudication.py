#!/usr/bin/env python3
"""Track A real-OSS blinded human adjudication workflow.

Generates private review packets for the pinned Track A corpus, creates empty
human verdict/adjudication templates, and scores completed sheets. The script
never fabricates human judgment and never treats producer triage as truth.

Privacy boundary: generated coordinator artifacts, reviewer packets, verdict
sheets and score outputs are measurement materials. Real cohort packets and
answer keys must not be committed to the public repository.
"""

from __future__ import annotations

import argparse
import hashlib

import json
import math
import os
import re
import statistics
import subprocess
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment  # noqa: E402
import scored_sheet_execution as execution  # noqa: E402
import verify_scored_sheet_provenance as sheet_provenance  # noqa: E402
from typing import Any

SCHEMA_MANIFEST = "mumei-demo.track-a-oss-adjudication-manifest/v0"
SCHEMA_PACKET = "mumei-demo.track-a-oss-blinded-packet/v0"
SCHEMA_ANSWER_KEY = "mumei-demo.track-a-oss-answer-key/v0"
SCHEMA_BLINDED_VERDICTS = "mumei-demo.track-a-oss-blinded-verdicts/v0"
SCHEMA_FINDING_ADJUDICATIONS = "mumei-demo.track-a-oss-finding-adjudications/v0"
SCHEMA_SCORE = "mumei-demo.track-a-oss-adjudication-score/v0"

PREREGISTRATION_DOC = "docs/analysis/2026-12-10-track-a-human-adjudication-preregistration.md"
PROVENANCE_BINDING_BOUNDARY = sheet_provenance.VERDICT_BOUNDARY
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
COMMIT_SHA_RE = re.compile(r"^[0-9a-f]{40}$")
REPO_RE = re.compile(r"^[^\s/]+/[^\s/]+$")
PRIVATE_SALT_RE = re.compile(r"^[0-9a-f]{32,}$")
FORBIDDEN_REVIEWER_TOKENS = frozenset(
    {"ai", "auto", "bot", "claude", "devin", "gpt", "llm", "model", "synthetic"}
)
POSITIVE_EVIDENCE_TIERS = frozenset({"verified_defect_evidence", "static_warning"})
VALID_DEFECT_CONFIDENCE = frozenset({"certain", "uncertain"})
VALID_FINDING_ADJUDICATION = frozenset({"confirmed_defect", "not_a_defect", "uncertain"})
VALID_MISSED_DISPOSITION = frozenset({"machine_detected", "machine_missed", "out_of_scope", "uncertain"})
MAX_PACKET_SOURCE_BYTES = 200_000

REVIEW_INSTRUCTIONS = (
    "Review this complete pinned source file independently, without using Mumei output, "
    "producer triage, or another reviewer's verdict. Report defects in the deterministic "
    "audit scope: arithmetic/bounds/overflow, unchecked arithmetic relying on unstated "
    "invariants, discarded errors, bounds/null dereference, resource lifecycle, reentrancy, "
    "CEI/access-control, and other concrete correctness or security defects you can justify "
    "from the pinned code. Style-only concerns and speculative hardening without a concrete "
    "failure condition are out of scope. Record a line or function whenever possible."
)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def canonical_bytes(doc: Any) -> bytes:
    return (json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode("utf-8")


def write_json(path: Path, doc: Any) -> None:
    """General-purpose regenerable JSON output: canonical atomic replace —
    existing overwrite semantics preserved, symlink target/parents refused,
    no partial target. Immutable evidence must use write_evidence_json."""
    path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.atomic_replace_bytes(path, canonical_bytes(doc))


def write_evidence_json(path: Path, doc: Any) -> None:
    """Immutable evidence artifact (reviewer packets, verdict templates):
    write-once-or-identical fail-closed — identical regeneration is tolerated,
    silent overwrite of differing bytes is never possible."""
    path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.write_bytes_once_or_identical(path, canonical_bytes(doc))


def write_private_evidence_json(path: Path, doc: Any) -> None:
    """Private immutable evidence (coordinator answer key, manifest):
    write-once-or-identical with owner-only 0o600 mode preserved."""
    path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.write_bytes_once_or_identical(path, canonical_bytes(doc), private=True)


def write_private_json(path: Path, doc: Any) -> None:
    """User-supplied regenerable private output (adjudication/score templates):
    atomic replace with owner-only 0o600 mode — symlink target/parents refused,
    no partial target, existing overwrite CLI semantics preserved."""
    path.parent.mkdir(parents=True, exist_ok=True)
    evidence_containment.atomic_replace_bytes(path, canonical_bytes(doc), private=True)


def _strict_object_pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate object key {key!r}")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str):
    raise ValueError(f"non-finite JSON constant rejected: {value}")


def _strict_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"numeric literal overflows to non-finite: {value!r}")
    return result


def strict_json_loads_bytes(raw: bytes, label: str) -> Any:
    """Strict JSON input: UTF-8, no duplicate keys, no NaN/Infinity literals,
    no float overflow to non-finite. Raises ValueError on any violation."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label}: invalid UTF-8") from exc
    try:
        return json.loads(
            text,
            object_pairs_hook=_strict_object_pairs,
            parse_constant=_reject_nonfinite_constant,
            parse_float=_strict_float,
        )
    except json.JSONDecodeError as exc:
        raise ValueError(f"{label}: malformed JSON: {exc}") from exc


def load_json(path: Path) -> Any:
    """Strict fail-closed JSON input for every adjudication-family artifact.
    Duplicate keys, NaN/Infinity literals and non-finite float overflow are
    rejected with ValueError; generated artifacts always round-trip through
    this parser."""
    return strict_json_loads_bytes(path.read_bytes(), str(path))


def validate_corpus_structure(corpus: Any) -> list[str]:
    """Fail-closed structural validation of the corpus manifest before any
    field is consumed: type confusion and missing keys become controlled
    validation problems, never uncaught KeyError/AttributeError tracebacks."""
    problems: list[str] = []
    if not isinstance(corpus, dict):
        return ["corpus manifest root is not an object"]
    if "runs" not in corpus:
        problems.append("corpus manifest runs key is missing")
        return problems
    runs = corpus["runs"]
    if not isinstance(runs, list):
        problems.append("corpus manifest runs is not a list")
        return problems
    for index, run in enumerate(runs):
        label = f"corpus run {index}"
        if not isinstance(run, dict):
            problems.append(f"{label} is not an object")
            continue
        for key in ("run_id", "repo", "commit_sha", "language", "audit_json", "sarif_json"):
            if not isinstance(run.get(key), str) or not run.get(key):
                problems.append(f"{label}.{key} is missing or not a non-empty string")
        for key in ("audit_json_sha256", "sarif_json_sha256"):
            if not valid_sha(run.get(key)):
                problems.append(f"{label}.{key} is not lowercase hex sha256 text")
        files = run.get("files")
        if not isinstance(files, list) or any(not isinstance(item, str) for item in files):
            problems.append(f"{label}.files is not a list of strings")
    return problems


def script_sha256() -> str:
    return sha256_file(Path(__file__))


def expect_keys(obj: dict[str, Any], required: set[str], optional: set[str], label: str, problems: list[str]) -> None:
    missing = sorted(required - obj.keys())
    extra = sorted(obj.keys() - required - optional)
    if missing:
        problems.append(f"{label}: missing keys {missing}")
    if extra:
        problems.append(f"{label}: unexpected keys {extra}")


def valid_sha(value: Any) -> bool:
    return isinstance(value, str) and SHA256_RE.fullmatch(value) is not None


def valid_commit_sha(value: Any) -> bool:
    return isinstance(value, str) and COMMIT_SHA_RE.fullmatch(value) is not None


def valid_repo_name(value: Any) -> bool:
    return isinstance(value, str) and REPO_RE.fullmatch(value) is not None


def valid_nonempty_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def valid_relative_path(value: Any) -> bool:
    if not isinstance(value, str) or not value or value.startswith(("/", "\\")) or "\\" in value:
        return False
    parts = Path(value).parts
    return bool(parts) and all(part not in {"", ".", ".."} for part in parts)


def parse_repo_sources(values: list[str]) -> dict[str, Path]:
    result: dict[str, Path] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"--repo-source must be owner/repo=path, got {value!r}")
        repo, raw_path = value.split("=", 1)
        if not repo or "/" not in repo:
            raise ValueError(f"invalid repository name in --repo-source {value!r}")
        path = Path(raw_path)
        if not path.is_dir():
            raise ValueError(f"source checkout for {repo} does not exist: {path}")
        if repo in result:
            raise ValueError(f"duplicate --repo-source for {repo}")
        result[repo] = path
    return result


def corpus_path_matches(source_file: str, rel_path: str, repo: str | None = None) -> bool:
    normalized = source_file.replace("\\", "/")
    if repo:
        repo_dir = repo.rsplit("/", 1)[-1]
        return normalized == rel_path or normalized.endswith(f"/{repo_dir}/{rel_path}")
    return normalized == rel_path or normalized.endswith("/" + rel_path)


def machine_function_guess(message: str) -> str | None:
    match = re.search(r"`([^`]+)`", message)
    return match.group(1) if match else None


def git_output(repo_path: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise ValueError(f"git {' '.join(args)} failed for {repo_path}: {result.stderr.strip()}")
    return result.stdout.strip()


def verify_pristine_checkout(repo_path: Path, commit_sha: str) -> str | None:
    """Return a problem unless the checkout is exactly the pinned clean commit."""
    try:
        head = git_output(repo_path, "rev-parse", "HEAD")
        status = git_output(repo_path, "status", "--porcelain")
    except ValueError as exc:
        return str(exc)
    if head != commit_sha:
        return f"checkout HEAD {head} does not match pinned commit {commit_sha}"
    if status:
        return "checkout has uncommitted or untracked content"
    return None


def validate_manifest(manifest: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(manifest, dict):
        return ["manifest is not an object"]
    expect_keys(
        manifest,
        {
            "schema",
            "generator_script_sha256",
            "preregistration",
            "proof_dir",
            "corpus_manifest_sha256",
            "triage_verdicts_sha256",
            "salt_sha256",
            "answer_key_sha256",
            "review_unit_count",
            "machine_positive_row_count",
            "packets",
            "blinding",
        },
        set(),
        "manifest",
        problems,
    )
    if manifest.get("schema") != SCHEMA_MANIFEST:
        problems.append("manifest schema mismatch")
    if manifest.get("preregistration") != PREREGISTRATION_DOC:
        problems.append("manifest preregistration path mismatch")
    if not valid_nonempty_text(manifest.get("proof_dir")):
        problems.append("manifest proof_dir is not a non-empty string")
    for key in ("generator_script_sha256", "corpus_manifest_sha256", "triage_verdicts_sha256", "salt_sha256", "answer_key_sha256"):
        if not valid_sha(manifest.get(key)):
            problems.append(f"manifest {key} is not a sha256")
    packets = manifest.get("packets")
    if not isinstance(packets, list) or not packets:
        problems.append("manifest packets must be a non-empty list")
    else:
        packet_ids = [packet.get("packet_id") if isinstance(packet, dict) else None for packet in packets]
        if all(isinstance(packet_id, str) for packet_id in packet_ids) and packet_ids != sorted(packet_ids):
            problems.append("manifest packets are not ordered by packet_id")
        seen: set[str] = set()
        for index, packet in enumerate(packets):
            if not isinstance(packet, dict):
                problems.append(f"manifest packet {index} is not an object")
                continue
            expect_keys(
                packet,
                {"packet_id", "repo", "commit_sha", "path", "language", "source_sha256", "source_bytes", "packet_sha256"},
                set(),
                f"manifest packet {index}",
                problems,
            )
            packet_id = packet.get("packet_id")
            if not valid_sha(packet_id):
                problems.append(f"manifest packet {index} has invalid packet_id")
            elif packet_id in seen:
                problems.append(f"manifest duplicate packet_id {packet_id}")
            else:
                seen.add(packet_id)
            if not valid_repo_name(packet.get("repo")):
                problems.append(f"manifest packet {index} has invalid repo")
            if not valid_commit_sha(packet.get("commit_sha")):
                problems.append(f"manifest packet {index} has invalid commit_sha")
            if not valid_relative_path(packet.get("path")):
                problems.append(f"manifest packet {index} has invalid path")
            if not valid_nonempty_text(packet.get("language")):
                problems.append(f"manifest packet {index} has invalid language")
            if not valid_sha(packet.get("source_sha256")):
                problems.append(f"manifest packet {index} has invalid source_sha256")
            if not valid_sha(packet.get("packet_sha256")):
                problems.append(f"manifest packet {index} has invalid packet_sha256")
            if (
                isinstance(packet.get("source_bytes"), bool)
                or not isinstance(packet.get("source_bytes"), int)
                or not 0 < packet["source_bytes"] <= MAX_PACKET_SOURCE_BYTES
            ):
                problems.append(f"manifest packet {index} has invalid source_bytes")
    if isinstance(manifest.get("review_unit_count"), bool) or manifest.get("review_unit_count") != (
        len(packets) if isinstance(packets, list) else None
    ):
        problems.append("manifest review_unit_count does not match packets")
    if (
        isinstance(manifest.get("machine_positive_row_count"), bool)
        or not isinstance(manifest.get("machine_positive_row_count"), int)
        or manifest["machine_positive_row_count"] < 0
    ):
        problems.append("manifest machine_positive_row_count invalid")
    blinding = manifest.get("blinding")
    if not isinstance(blinding, dict):
        problems.append("manifest blinding declaration missing or false")
    else:
        expect_keys(
            blinding,
            {
                "machine_outputs_removed_from_reviewer_packets",
                "producer_triage_removed_from_reviewer_packets",
                "coordinator_material_private",
            },
            set(),
            "manifest blinding",
            problems,
        )
        if any(blinding.get(key) is not True for key in blinding):
            problems.append("manifest blinding declaration missing or false")
    return problems


def validate_answer_key(answer_key: Any) -> list[str]:
    problems: list[str] = []
    if not isinstance(answer_key, dict):
        return ["answer key is not an object"]
    expect_keys(
        answer_key,
        {"schema", "salt", "salt_sha256", "proof_dir", "corpus_manifest_sha256", "triage_verdicts_sha256", "units"},
        set(),
        "answer key",
        problems,
    )
    if answer_key.get("schema") != SCHEMA_ANSWER_KEY:
        problems.append("answer key schema mismatch")
    if not valid_nonempty_text(answer_key.get("proof_dir")):
        problems.append("answer key proof_dir is not a non-empty string")
    for key in ("corpus_manifest_sha256", "triage_verdicts_sha256"):
        if not valid_sha(answer_key.get(key)):
            problems.append(f"answer key {key} is not a sha256")
    if not isinstance(answer_key.get("salt"), str) or not PRIVATE_SALT_RE.fullmatch(answer_key["salt"]):
        problems.append("answer key salt is not private lowercase hex of at least 32 chars")
    if sha256_bytes(str(answer_key.get("salt", "")).encode()) != answer_key.get("salt_sha256"):
        problems.append("answer key salt_sha256 mismatch")
    units = answer_key.get("units")
    if not isinstance(units, list) or not units:
        problems.append("answer key units must be non-empty")
    else:
        for index, unit in enumerate(units):
            if not isinstance(unit, dict):
                problems.append(f"answer key unit {index} is not an object")
                continue
            expect_keys(
                unit,
                {"packet_id", "repo", "commit_sha", "path", "language", "source_sha256", "source_bytes", "packet_sha256", "machine_positive_rows"},
                set(),
                f"answer key unit {index}",
                problems,
            )
            rows = unit.get("machine_positive_rows")
            if not isinstance(rows, list):
                problems.append(f"answer key unit {index} machine_positive_rows is not a list")
                continue
            for row_index, row in enumerate(rows):
                if not isinstance(row, dict):
                    problems.append(f"answer key unit {index} row {row_index} is not an object")
                    continue
                expect_keys(
                    row,
                    {"fingerprint", "message", "evidence_tier", "verification_basis", "function_guess", "line"},
                    set(),
                    f"answer key unit {index} row {row_index}",
                    problems,
                )
                if not valid_sha(row.get("fingerprint")):
                    problems.append(f"answer key unit {index} row {row_index} invalid fingerprint")
                if row.get("evidence_tier") not in POSITIVE_EVIDENCE_TIERS:
                    problems.append(f"answer key unit {index} row {row_index} is not a positive evidence tier")
                if not isinstance(row.get("message"), str) or not row["message"].strip():
                    problems.append(f"answer key unit {index} row {row_index} empty message")
                if not isinstance(row.get("verification_basis"), str) or not row["verification_basis"].strip():
                    problems.append(f"answer key unit {index} row {row_index} empty verification_basis")
                if row.get("function_guess") is not None and (
                    not isinstance(row.get("function_guess"), str) or not row["function_guess"].strip()
                ):
                    problems.append(f"answer key unit {index} row {row_index} invalid function_guess")
                if row.get("line") is not None and (
                    isinstance(row.get("line"), bool) or not isinstance(row.get("line"), int) or row["line"] <= 0
                ):
                    problems.append(f"answer key unit {index} row {row_index} invalid line")
    return problems


def validate_cross_manifest_answer(
    manifest: dict[str, Any], answer_key: dict[str, Any], answer_key_bytes: bytes | None = None
) -> list[str]:
    problems = validate_manifest(manifest) + validate_answer_key(answer_key)
    if problems:
        return problems
    actual_answer_bytes = canonical_bytes(answer_key) if answer_key_bytes is None else answer_key_bytes
    if sha256_bytes(actual_answer_bytes) != manifest["answer_key_sha256"]:
        problems.append("manifest answer_key_sha256 does not match answer key bytes")
    if answer_key["salt_sha256"] != manifest["salt_sha256"]:
        problems.append("answer key salt hash does not match manifest")
    for key in ("corpus_manifest_sha256", "triage_verdicts_sha256"):
        if answer_key[key] != manifest[key]:
            problems.append(f"answer key {key} does not match manifest")
    key_by_id = {unit["packet_id"]: unit for unit in answer_key["units"]}
    if set(key_by_id) != {packet["packet_id"] for packet in manifest["packets"]}:
        problems.append("answer key packet ids do not exactly cover manifest packets")
    positive_count = sum(len(unit["machine_positive_rows"]) for unit in answer_key["units"])
    if positive_count != manifest["machine_positive_row_count"]:
        problems.append("manifest machine_positive_row_count does not match answer key rows")
    fingerprints = [
        row["fingerprint"]
        for unit in answer_key["units"]
        for row in unit["machine_positive_rows"]
        if isinstance(row, dict) and isinstance(row.get("fingerprint"), str)
    ]
    if len(fingerprints) != len(set(fingerprints)):
        problems.append("answer key contains duplicate machine positive fingerprints")
    for packet in manifest["packets"]:
        unit = key_by_id.get(packet["packet_id"])
        if not unit:
            continue
        for key in ("repo", "commit_sha", "path", "language", "source_sha256", "source_bytes", "packet_sha256"):
            if unit[key] != packet[key]:
                problems.append(f"answer key/manifest mismatch for {packet['packet_id']} field {key}")
    return problems


def validate_packet_files(coordinator_dir: Path, manifest: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    packet_dir = coordinator_dir.parent / "reviewer" / "packets"
    for packet in manifest.get("packets", []):
        packet_id = packet.get("packet_id")
        path = packet_dir / f"{packet_id}.json"
        if not path.is_file():
            problems.append(f"reviewer packet missing for {packet_id}")
            continue
        if sha256_file(path) != packet.get("packet_sha256"):
            problems.append(f"reviewer packet digest mismatch for {packet_id}")
    return problems


def load_coordinator(coordinator_dir: Path) -> tuple[dict[str, Any], dict[str, Any], list[str]]:
    manifest_path = coordinator_dir / "manifest.json"
    answer_path = coordinator_dir / "answer-key.json"
    if not manifest_path.is_file() or not answer_path.is_file():
        return {}, {}, ["coordinator directory must contain manifest.json and answer-key.json"]
    try:
        manifest = load_json(manifest_path)
        answer_key = load_json(answer_path)
    except (OSError, ValueError) as exc:
        return {}, {}, [f"coordinator input error: {exc}"]
    return manifest, answer_key, validate_cross_manifest_answer(manifest, answer_key, answer_path.read_bytes())


def generate_packets(args: argparse.Namespace) -> int:
    proof_dir = Path(args.proof_dir)
    out_dir = Path(args.output_dir)
    if not PRIVATE_SALT_RE.fullmatch(args.salt):
        print("track-a adjudication: salt must be lowercase hex of at least 32 characters", file=sys.stderr)
        return 2
    corpus_path = proof_dir / "corpus_manifest.json"
    triage_path = proof_dir / "triage_verdicts.json"
    if not corpus_path.is_file() or not triage_path.is_file():
        print("track-a adjudication: proof dir lacks corpus_manifest.json or triage_verdicts.json", file=sys.stderr)
        return 2
    try:
        corpus = load_json(corpus_path)
        strict_json_loads_bytes(triage_path.read_bytes(), str(triage_path))
        repo_sources = parse_repo_sources(args.repo_source)
    except (OSError, ValueError) as exc:
        print(f"track-a adjudication: input error: {exc}", file=sys.stderr)
        return 2
    if not isinstance(corpus, dict) or corpus.get("schema") != "mumei-demo.track-a-oss-corpus-manifest/v0":
        print("track-a adjudication: unsupported corpus manifest schema", file=sys.stderr)
        return 2
    structure_problems = validate_corpus_structure(corpus)
    if structure_problems:
        for problem in structure_problems[:20]:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        if len(structure_problems) > 20:
            print(f"track-a adjudication: {len(structure_problems) - 20} additional problem(s) omitted", file=sys.stderr)
        return 2

    problems: list[str] = []
    packet_entries: list[dict[str, Any]] = []
    pending_packets: list[tuple[Path, dict[str, Any], bytes]] = []
    answer_units: list[dict[str, Any]] = []
    positive_total = 0
    verified_repos: dict[str, str] = {}
    for run in corpus.get("runs", []):
        repo = run.get("repo")
        if repo not in repo_sources:
            problems.append(f"missing --repo-source for {repo}")
            continue
        if repo in verified_repos:
            if verified_repos[repo] != run["commit_sha"]:
                problems.append(f"{repo}: multiple pinned commits require separate pristine checkouts")
                continue
        else:
            checkout_problem = verify_pristine_checkout(repo_sources[repo], run["commit_sha"])
            if checkout_problem is not None:
                problems.append(f"{repo}: {checkout_problem}")
                continue
            verified_repos[repo] = run["commit_sha"]
        audit_path = proof_dir / run["audit_json"]
        sarif_path = proof_dir / run["sarif_json"]
        if not audit_path.is_file() or not sarif_path.is_file():
            problems.append(f"{run.get('run_id')}: audit/sarif artifact missing")
            continue
        try:
            audit_bytes = audit_path.read_bytes()
            sarif_bytes = sarif_path.read_bytes()
        except OSError:
            problems.append(f"{run.get('run_id')}: audit/sarif artifact unreadable")
            continue
        if sha256_bytes(audit_bytes) != run.get("audit_json_sha256"):
            problems.append(f"{run.get('run_id')}: audit artifact digest mismatch")
            continue
        if sha256_bytes(sarif_bytes) != run.get("sarif_json_sha256"):
            problems.append(f"{run.get('run_id')}: sarif artifact digest mismatch")
            continue
        try:
            strict_json_loads_bytes(sarif_bytes, str(sarif_path))
        except ValueError:
            problems.append(f"{run.get('run_id')}: sarif artifact is not valid json")
            continue
        try:
            audit = strict_json_loads_bytes(audit_bytes, str(audit_path))
        except ValueError:
            problems.append(f"{run.get('run_id')}: audit artifact is not valid json")
            continue
        if not isinstance(audit, dict) or "findings" not in audit or not isinstance(audit.get("findings"), list):
            problems.append(f"{run.get('run_id')}: audit artifact root is not an object with a findings list")
            continue
        rows_by_file: dict[str, list[dict[str, Any]]] = {path: [] for path in run.get("files", [])}
        for row in audit.get("findings", []):
            if not isinstance(row, dict):
                problems.append(f"{run.get('run_id')}: audit finding row is not an object")
                continue
            evidence_tier = row.get("evidence_tier")
            if evidence_tier is not None and not isinstance(evidence_tier, str):
                problems.append(f"{run.get('run_id')}: audit finding evidence_tier is not a string or null")
                continue
            if evidence_tier not in POSITIVE_EVIDENCE_TIERS:
                continue
            source_file = str(row.get("source_file", ""))
            matched = [path for path in rows_by_file if corpus_path_matches(source_file, path, repo)]
            if len(matched) != 1:
                problems.append(f"{run.get('run_id')}: positive finding does not map to exactly one corpus file: {row.get('message')}")
                continue
            rows_by_file[matched[0]].append(
                {
                    "fingerprint": row.get("fingerprint"),
                    "message": row.get("message"),
                    "evidence_tier": row.get("evidence_tier"),
                    "verification_basis": row.get("verification_basis"),
                    "function_guess": machine_function_guess(str(row.get("message", ""))),
                    "line": row.get("line"),
                }
            )
        for rel_path in run.get("files", []):
            if Path(rel_path).is_absolute() or ".." in Path(rel_path).parts:
                problems.append(f"{repo}:{rel_path}: corpus path escapes the source checkout")
                continue
            source_path = repo_sources[repo] / rel_path
            if not source_path.is_file():
                problems.append(f"{repo}:{rel_path}: source file missing")
                continue
            data = source_path.read_bytes()
            if len(data) > MAX_PACKET_SOURCE_BYTES:
                problems.append(f"{repo}:{rel_path}: source exceeds {MAX_PACKET_SOURCE_BYTES} bytes")
                continue
            try:
                text = data.decode("utf-8")
            except UnicodeDecodeError:
                problems.append(f"{repo}:{rel_path}: source is not utf-8")
                continue
            source_sha = sha256_bytes(data)
            packet_key = f"{repo}\0{run['commit_sha']}\0{rel_path}"
            packet_id = hashlib.sha256((args.salt + "\0" + packet_key).encode()).hexdigest()
            license_text = None
            license_paths = sorted(
                path
                for path in repo_sources[repo].iterdir()
                if path.is_file() and path.name.upper().startswith(("LICENSE", "LICENCE", "COPYING", "NOTICE"))
            )
            license_parts = []
            for license_path in license_paths:
                try:
                    license_parts.append(f"--- {license_path.name} ---\n" + license_path.read_text(encoding="utf-8"))
                except UnicodeDecodeError:
                    continue
            if license_parts:
                license_text = "\n".join(license_parts)
            if license_text is None:
                problems.append(f"{repo}: no readable LICENSE/COPYING notice found")
                continue
            packet = {
                "schema": SCHEMA_PACKET,
                "packet_id": packet_id,
                "review_unit": {
                    "repo": repo,
                    "commit_sha": run["commit_sha"],
                    "path": rel_path,
                    "language": run["language"],
                },
                "source": {
                    "text": text,
                    "sha256": source_sha,
                    "byte_length": len(data),
                    "line_count": 0 if text == "" else text.count("\n") + (0 if text.endswith("\n") else 1),
                },
                "license_notice": license_text,
                "review_instructions": REVIEW_INSTRUCTIONS,
                "blinding": {
                    "machine_outputs_present": False,
                    "producer_triage_present": False,
                    "reviewer_must_not_inspect_coordinator_artifacts": True,
                },
                "boundary": (
                    "This packet is a finite human review unit. A reviewer verdict is human judgment about the pinned code, "
                    "never proof of correctness, adequacy, absence of defects, implementation approval, or production acceptance."
                ),
            }
            packet_path = out_dir / "reviewer" / "packets" / f"{packet_id}.json"
            packet_bytes = canonical_bytes(packet)
            entry = {
                "packet_id": packet_id,
                "packet_sha256": sha256_bytes(packet_bytes),
                "repo": repo,
                "commit_sha": run["commit_sha"],
                "path": rel_path,
                "language": run["language"],
                "source_sha256": source_sha,
                "source_bytes": len(data),
            }
            pending_packets.append((packet_path, packet, packet_bytes))
            packet_entries.append(entry)
            positive_rows = rows_by_file[rel_path]
            positive_total += len(positive_rows)
            answer_units.append(
                {
                    **entry,
                    "machine_positive_rows": positive_rows,
                }
            )
    if problems:
        for problem in problems[:20]:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        if len(problems) > 20:
            print(f"track-a adjudication: {len(problems) - 20} additional problem(s) omitted", file=sys.stderr)
        return 2

    packet_entries.sort(key=lambda item: item["packet_id"])
    answer_units.sort(key=lambda item: item["packet_id"])
    salt_sha = sha256_bytes(args.salt.encode())
    answer_key = {
        "schema": SCHEMA_ANSWER_KEY,
        "salt": args.salt,
        "salt_sha256": salt_sha,
        "proof_dir": str(proof_dir),
        "corpus_manifest_sha256": sha256_file(corpus_path),
        "triage_verdicts_sha256": sha256_file(triage_path),
        "units": answer_units,
    }
    answer_path = out_dir / "coordinator" / "answer-key.json"
    answer_key_bytes = canonical_bytes(answer_key)
    manifest = {
        "schema": SCHEMA_MANIFEST,
        "generator_script_sha256": script_sha256(),
        "preregistration": PREREGISTRATION_DOC,
        "proof_dir": str(proof_dir),
        "corpus_manifest_sha256": sha256_file(corpus_path),
        "triage_verdicts_sha256": sha256_file(triage_path),
        "salt_sha256": salt_sha,
        "answer_key_sha256": sha256_bytes(answer_key_bytes),
        "review_unit_count": len(packet_entries),
        "machine_positive_row_count": positive_total,
        "packets": packet_entries,
        "blinding": {
            "machine_outputs_removed_from_reviewer_packets": True,
            "producer_triage_removed_from_reviewer_packets": True,
            "coordinator_material_private": True,
        },
    }
    manifest_path = out_dir / "coordinator" / "manifest.json"
    verdict_template = {
        "schema": SCHEMA_BLINDED_VERDICTS,
        "reviewer_id": "",
        "completion_declaration": False,
        "packets": [
            {
                "packet_id": packet["packet_id"],
                "review_duration_seconds": None,
                "defect_reports": [],
                "notes": "",
            }
            for packet in packet_entries
        ],
        "boundary": (
            "Fill only after completing independent blinded review. Setting completion_declaration to true is the reviewer's "
            "attestation that they are a human independent reviewer and did not inspect coordinator artifacts, Mumei outputs, "
            "producer triage, another reviewer's verdicts, or public discussion of the pinned findings before completing this sheet."
        ),
    }
    validation_problems = validate_cross_manifest_answer(manifest, answer_key, answer_key_bytes)
    if validation_problems:
        print("track-a adjudication: internal validation failed", file=sys.stderr)
        for problem in validation_problems:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        return 2
    # validate-before-write: every validation gate has passed at this point.
    # Only now are artifacts written, so a failed generation never leaves
    # partial cohort output. Each emitted artifact round-trips through the
    # strict JSON input parser before write.
    artifacts: list[tuple[Path, bytes, bool]] = []
    for packet_path, packet, packet_bytes in pending_packets:
        artifacts.append((packet_path, packet_bytes, False))
    artifacts.append((answer_path, answer_key_bytes, True))
    artifacts.append((manifest_path, canonical_bytes(manifest), True))
    artifacts.append((out_dir / "reviewer" / "blinded-verdicts-template.json", canonical_bytes(verdict_template), False))
    for artifact_path, artifact_bytes, _private in artifacts:
        strict_json_loads_bytes(artifact_bytes, f"generated artifact {artifact_path.name}")
    for artifact_path, artifact_bytes, private in artifacts:
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        evidence_containment.write_bytes_once_or_identical(artifact_path, artifact_bytes, private=private)
    print(json.dumps({"status": "generated", "review_units": len(packet_entries), "machine_positive_rows": positive_total}, sort_keys=True))
    return 0


def reviewer_id_problems(reviewer_id: Any) -> list[str]:
    if not isinstance(reviewer_id, str) or not reviewer_id.strip():
        return ["reviewer_id must be a non-empty human pseudonym"]
    if reviewer_id != reviewer_id.strip():
        return ["reviewer_id must not contain leading/trailing whitespace"]
    tokens = set(re.split(r"[^a-z0-9]+", reviewer_id.lower()))
    bad = sorted(tokens & FORBIDDEN_REVIEWER_TOKENS)
    if bad:
        return [f"reviewer_id contains forbidden automated/synthetic token(s): {bad}"]
    return []


def validate_blinded_sheet(sheet: Any, manifest: dict[str, Any], path_label: str = "blinded verdict sheet") -> list[str]:
    problems: list[str] = []
    if not isinstance(sheet, dict):
        return [f"{path_label}: not an object"]
    expect_keys(
        sheet,
        {"schema", "reviewer_id", "completion_declaration", "packets", "boundary"},
        set(),
        path_label,
        problems,
    )
    if sheet.get("schema") != SCHEMA_BLINDED_VERDICTS:
        problems.append(f"{path_label}: schema mismatch")
    problems.extend(f"{path_label}: {p}" for p in reviewer_id_problems(sheet.get("reviewer_id")))
    if sheet.get("completion_declaration") is not True:
        problems.append(f"{path_label}: completion_declaration is not true")
    expected = [packet["packet_id"] for packet in manifest.get("packets", [])]
    rows = sheet.get("packets")
    if not isinstance(rows, list):
        problems.append(f"{path_label}: packets is not a list")
        return problems
    if [row.get("packet_id") if isinstance(row, dict) else None for row in rows] != expected:
        problems.append(f"{path_label}: packet order/coverage does not exactly match manifest")
    for index, row in enumerate(rows):
        if not isinstance(row, dict):
            problems.append(f"{path_label}: packet row {index} is not an object")
            continue
        expect_keys(
            row,
            {"packet_id", "review_duration_seconds", "defect_reports", "notes"},
            set(),
            f"{path_label}: packet row {index}",
            problems,
        )
        duration = row.get("review_duration_seconds")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)) or not math.isfinite(duration) or duration <= 0:
            problems.append(f"{path_label}: packet row {index} lacks positive review duration")
        if not isinstance(row.get("notes"), str):
            problems.append(f"{path_label}: packet row {index} notes must be a string")
        reports = row.get("defect_reports")
        if not isinstance(reports, list):
            problems.append(f"{path_label}: packet row {index} defect_reports is not a list")
            continue
        seen_defects: set[str] = set()
        for defect_index, defect in enumerate(reports):
            label = f"{path_label}: packet row {index} defect {defect_index}"
            if not isinstance(defect, dict):
                problems.append(f"{label}: not an object")
                continue
            expect_keys(
                defect,
                {"defect_id", "description", "in_scope", "confidence"},
                {"function", "line_start", "line_end", "severity"},
                label,
                problems,
            )
            defect_id = defect.get("defect_id")
            if not isinstance(defect_id, str) or not defect_id.strip():
                problems.append(f"{label}: empty defect_id")
            elif defect_id in seen_defects:
                problems.append(f"{label}: duplicate defect_id")
            else:
                seen_defects.add(defect_id)
            if not isinstance(defect.get("description"), str) or not defect["description"].strip():
                problems.append(f"{label}: empty description")
            if not isinstance(defect.get("in_scope"), bool):
                problems.append(f"{label}: in_scope must be boolean")
            if defect.get("confidence") not in VALID_DEFECT_CONFIDENCE:
                problems.append(f"{label}: invalid confidence")
            for text_key in ("function", "severity"):
                if text_key in defect and not valid_nonempty_text(defect[text_key]):
                    problems.append(f"{label}: {text_key} must be a non-empty string")
            for line_key in ("line_start", "line_end"):
                if line_key in defect and (
                    isinstance(defect[line_key], bool) or not isinstance(defect[line_key], int) or defect[line_key] <= 0
                ):
                    problems.append(f"{label}: {line_key} must be positive integer")
            line_values_valid = all(
                key not in defect
                or (not isinstance(defect[key], bool) and isinstance(defect[key], int) and defect[key] > 0)
                for key in ("line_start", "line_end")
            )
            if line_values_valid and "line_start" in defect and "line_end" in defect and defect["line_end"] < defect["line_start"]:
                problems.append(f"{label}: line_end before line_start")
    return problems


def load_valid_blinded_sheet(path: Path, manifest: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    try:
        sheet = load_json(path)
    except (OSError, ValueError) as exc:
        return {}, [f"{path}: input error {exc}"]
    return sheet, validate_blinded_sheet(sheet, manifest, str(path))


def generate_adjudication_template(args: argparse.Namespace) -> int:
    coordinator_dir = Path(args.coordinator_dir)
    manifest, answer_key, problems = load_coordinator(coordinator_dir)
    if problems:
        for problem in problems:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        return 2
    packet_problems = validate_packet_files(coordinator_dir, manifest)
    if packet_problems:
        for problem in packet_problems:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        return 2
    blinded_path = Path(args.blinded_verdicts)
    sheet, sheet_problems = load_valid_blinded_sheet(blinded_path, manifest)
    if sheet_problems:
        for problem in sheet_problems:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        return 2
    units = {unit["packet_id"]: unit for unit in answer_key["units"]}
    packet_sections = []
    for row in sheet["packets"]:
        unit = units[row["packet_id"]]
        machine_findings = []
        for finding in unit["machine_positive_rows"]:
            machine_findings.append({**finding, "adjudication": "", "rationale": ""})
        blinded_defects = []
        for defect in row["defect_reports"]:
            if defect["in_scope"] is not True:
                continue
            carried = {
                "defect_id": defect["defect_id"],
                "description": defect["description"],
                "in_scope": defect["in_scope"],
                "confidence": defect["confidence"],
            }
            for key in ("function", "line_start", "line_end", "severity"):
                if key in defect:
                    carried[key] = defect[key]
            blinded_defects.append(
                {
                    **carried,
                    "machine_visibility": "",
                    "machine_fingerprint": None,
                    "rationale": "",
                }
            )
        packet_sections.append(
            {
                "packet_id": row["packet_id"],
                "machine_findings": machine_findings,
                "blinded_defects": blinded_defects,
            }
        )
    template = {
        "schema": SCHEMA_FINDING_ADJUDICATIONS,
        "reviewer_id": sheet["reviewer_id"],
        "completion_declaration": False,
        "blinded_verdicts_sha256": sha256_file(blinded_path),
        "manifest_sha256": sha256_file(coordinator_dir / "manifest.json"),
        "packets": packet_sections,
        "boundary": (
            "Complete only after the blinded verdict sheet is final. Labels are independent human adjudications; "
            "they are not producer judgments and do not establish correctness or defect absence."
        ),
    }
    write_private_json(Path(args.output), template)
    print(json.dumps({"status": "generated", "reviewer_id": sheet["reviewer_id"]}, sort_keys=True))
    return 0


def validate_adjudication_sheet(
    sheet: Any,
    manifest: dict[str, Any],
    answer_key: dict[str, Any],
    path_label: str = "finding adjudication sheet",
) -> list[str]:
    problems: list[str] = []
    if not isinstance(sheet, dict):
        return [f"{path_label}: not an object"]
    expect_keys(
        sheet,
        {"schema", "reviewer_id", "completion_declaration", "blinded_verdicts_sha256", "manifest_sha256", "packets", "boundary"},
        set(),
        path_label,
        problems,
    )
    if sheet.get("schema") != SCHEMA_FINDING_ADJUDICATIONS:
        problems.append(f"{path_label}: schema mismatch")
    problems.extend(f"{path_label}: {p}" for p in reviewer_id_problems(sheet.get("reviewer_id")))
    if sheet.get("completion_declaration") is not True:
        problems.append(f"{path_label}: completion_declaration is not true")
    if not valid_sha(sheet.get("blinded_verdicts_sha256")):
        problems.append(f"{path_label}: invalid blinded verdict digest")
    if not valid_sha(sheet.get("manifest_sha256")):
        problems.append(f"{path_label}: invalid manifest digest")
    expected = [packet["packet_id"] for packet in manifest.get("packets", [])]
    rows = sheet.get("packets")
    if not isinstance(rows, list) or [row.get("packet_id") if isinstance(row, dict) else None for row in rows] != expected:
        problems.append(f"{path_label}: packet order/coverage does not exactly match manifest")
        return problems
    expected_units = {unit["packet_id"]: unit for unit in answer_key.get("units", []) if isinstance(unit, dict)}
    for index, packet in enumerate(rows):
        if not isinstance(packet, dict):
            problems.append(f"{path_label}: packet row {index} not object")
            continue
        expect_keys(packet, {"packet_id", "machine_findings", "blinded_defects"}, set(), f"{path_label}: packet row {index}", problems)
        expected_rows = expected_units.get(packet.get("packet_id"), {}).get("machine_positive_rows", [])
        actual_rows = packet.get("machine_findings", [])
        if not isinstance(actual_rows, list):
            problems.append(f"{path_label}: packet row {index} machine_findings is not a list")
            continue
        if [row.get("fingerprint") if isinstance(row, dict) else None for row in actual_rows] != [
            row.get("fingerprint") for row in expected_rows
        ]:
            problems.append(f"{path_label}: packet row {index} machine finding coverage/order does not match answer key")
        packet_fingerprints = {row.get("fingerprint") for row in expected_rows}
        for finding_index, finding in enumerate(actual_rows):
            label = f"{path_label}: packet {index} machine finding {finding_index}"
            if not isinstance(finding, dict):
                problems.append(f"{label}: not object")
                continue
            expect_keys(
                finding,
                {
                    "fingerprint",
                    "message",
                    "evidence_tier",
                    "verification_basis",
                    "function_guess",
                    "line",
                    "adjudication",
                    "rationale",
                },
                set(),
                label,
                problems,
            )
            if finding_index < len(expected_rows):
                expected_row = expected_rows[finding_index]
                for key in ("fingerprint", "message", "evidence_tier", "verification_basis", "function_guess", "line"):
                    if finding.get(key) != expected_row.get(key):
                        problems.append(f"{label}: {key} differs from answer key")
            if finding.get("adjudication") not in VALID_FINDING_ADJUDICATION:
                problems.append(f"{label}: invalid adjudication")
            if not isinstance(finding.get("rationale"), str) or not finding["rationale"].strip():
                problems.append(f"{label}: empty rationale")
        blinded_defect_rows = packet.get("blinded_defects", [])
        if not isinstance(blinded_defect_rows, list):
            problems.append(f"{path_label}: packet row {index} blinded_defects is not a list")
            continue
        for defect_index, defect in enumerate(blinded_defect_rows):
            label = f"{path_label}: packet {index} blinded defect {defect_index}"
            if not isinstance(defect, dict):
                problems.append(f"{label}: not object")
                continue
            expect_keys(
                defect,
                {"defect_id", "description", "in_scope", "confidence", "machine_visibility", "machine_fingerprint", "rationale"},
                {"function", "line_start", "line_end", "severity"},
                label,
                problems,
            )
            if not isinstance(defect.get("in_scope"), bool):
                problems.append(f"{label}: in_scope must be boolean")
            if defect.get("confidence") not in VALID_DEFECT_CONFIDENCE:
                problems.append(f"{label}: invalid confidence")
            if defect.get("machine_visibility") not in VALID_MISSED_DISPOSITION:
                problems.append(f"{label}: invalid machine_visibility")
            fp = defect.get("machine_fingerprint")
            if defect.get("machine_visibility") == "machine_detected":
                if not valid_sha(fp) or fp not in packet_fingerprints:
                    problems.append(f"{label}: machine_detected requires a valid machine fingerprint from the same packet")
            elif fp is not None:
                problems.append(f"{label}: machine_fingerprint must be null unless machine_detected")
            if not isinstance(defect.get("rationale"), str) or not defect["rationale"].strip():
                problems.append(f"{label}: empty rationale")
    return problems


def validate_adjudication_blinded_carryover(
    adjudication_sheet: dict[str, Any], blinded_sheet: dict[str, Any], path_label: str
) -> list[str]:
    """Require unblinded-stage blinded-defect rows to be exact carryovers.

    The digest pin proves which blinded sheet was submitted, but only this
    content comparison prevents adding, deleting, reordering, or rewriting the
    human's blinded defect reports when machine findings become visible.
    """
    problems: list[str] = []
    carried_keys = ("defect_id", "description", "in_scope", "confidence", "function", "line_start", "line_end", "severity")
    for packet_index, (blinded_packet, adjudicated_packet) in enumerate(
        zip(blinded_sheet.get("packets", []), adjudication_sheet.get("packets", []), strict=True)
    ):
        expected = [defect for defect in blinded_packet.get("defect_reports", []) if defect.get("in_scope") is True]
        actual = adjudicated_packet.get("blinded_defects", [])
        if len(expected) != len(actual):
            problems.append(f"{path_label}: packet {packet_index} blinded defect count differs from blinded sheet")
            continue
        for defect_index, (expected_defect, actual_defect) in enumerate(zip(expected, actual, strict=True)):
            for key in carried_keys:
                if key in expected_defect:
                    if key not in actual_defect or actual_defect[key] != expected_defect[key]:
                        problems.append(
                            f"{path_label}: packet {packet_index} defect {defect_index} carried field {key} differs"
                        )
                elif key in actual_defect:
                    problems.append(f"{path_label}: packet {packet_index} defect {defect_index} adds carried field {key}")
    return problems


def score(args: argparse.Namespace) -> int:
    try:
        bound = execution.prepare(args, "track-a", [Path(path) for path in args.adjudications])
    except execution.ExecutionBindingError as exc:
        return execution.refuse(str(exc))
    coordinator_dir = Path(args.coordinator_dir)
    manifest_path = coordinator_dir / "manifest.json"
    answer_path = coordinator_dir / "answer-key.json"
    if bound is None:
        manifest, answer_key, problems = load_coordinator(coordinator_dir)
    else:
        try:
            manifest_bytes = manifest_path.read_bytes()
            answer_bytes = answer_path.read_bytes()
            manifest = strict_json_loads_bytes(manifest_bytes, str(manifest_path))
            answer_key = strict_json_loads_bytes(answer_bytes, str(answer_path))
        except (OSError, ValueError) as exc:
            return execution.refuse(f"coordinator input error: {exc}")
        problems = validate_cross_manifest_answer(manifest, answer_key, answer_bytes)
    if problems:
        if bound is not None:
            return execution.refuse("; ".join(problems[:30]))
        for problem in problems:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        return 2
    problems.extend(validate_packet_files(coordinator_dir, manifest))
    blinded: dict[str, tuple[Path, dict[str, Any], str]] = {}
    for raw in args.blinded_verdicts:
        path = Path(raw)
        if bound is None:
            sheet, sheet_problems = load_valid_blinded_sheet(path, manifest)
        else:
            try:
                raw_blinded = path.read_bytes()
                sheet = strict_json_loads_bytes(raw_blinded, str(path))
            except (OSError, ValueError) as exc:
                problems.append(f"{path}: input error {exc}")
                continue
            sheet_problems = validate_blinded_sheet(sheet, manifest, str(path))
        if sheet_problems:
            problems.extend(sheet_problems)
        elif sheet["reviewer_id"] in blinded:
            problems.append(f"duplicate blinded sheet for reviewer {sheet['reviewer_id']}")
        else:
            blinded[sheet["reviewer_id"]] = (
                path, sheet, sha256_bytes(raw_blinded) if bound is not None else sha256_file(path),
            )
    adjudications: dict[str, tuple[Path, dict[str, Any], str]] = {}
    adjudication_bytes: dict[str, bytes] = {}
    for index, raw in enumerate(args.adjudications):
        path = Path(raw)
        try:
            raw_sheet_bytes = bound.sheets[index].raw if bound is not None else path.read_bytes()
        except OSError as exc:
            problems.append(f"{path}: input error {exc}")
            continue
        try:
            sheet = strict_json_loads_bytes(raw_sheet_bytes, str(path))
        except ValueError as exc:
            problems.append(f"{path}: input error {exc}")
            continue
        sheet_problems = validate_adjudication_sheet(sheet, manifest, answer_key, str(path))
        if sheet_problems:
            problems.extend(sheet_problems)
        elif sheet["reviewer_id"] in adjudications:
            problems.append(f"duplicate adjudication sheet for reviewer {sheet['reviewer_id']}")
        else:
            adjudications[sheet["reviewer_id"]] = (path, sheet, hashlib.sha256(raw_sheet_bytes).hexdigest())
            adjudication_bytes[raw] = raw_sheet_bytes
    primary = args.primary_reviewer
    if primary not in blinded:
        problems.append("primary reviewer lacks a valid blinded verdict sheet")
    if primary not in adjudications:
        problems.append("primary reviewer lacks a valid finding adjudication sheet")
    for reviewer, (_, sheet, digest) in list(adjudications.items()):
        blinded_entry = blinded.get(reviewer)
        if blinded_entry is None:
            problems.append(f"adjudication reviewer {reviewer} lacks blinded sheet")
        elif sheet["blinded_verdicts_sha256"] != blinded_entry[2]:
            problems.append(f"adjudication reviewer {reviewer} does not pin the submitted blinded sheet bytes")
        else:
            problems.extend(validate_adjudication_blinded_carryover(sheet, blinded_entry[1], f"adjudication reviewer {reviewer}"))
    manifest_digest = sha256_bytes(manifest_bytes) if bound is not None else sha256_file(manifest_path)
    for reviewer, (_, sheet, _) in adjudications.items():
        if sheet.get("manifest_sha256") != manifest_digest:
            problems.append(f"adjudication reviewer {reviewer} pins a different manifest")
    strict_pairs: dict[str, str] = {}
    if args.sheet_provenance:
        for item in args.sheet_provenance:
            sheet_key, sep, session_dir = item.partition("=")
            if not sep or not sheet_key or not session_dir:
                problems.append(f"malformed --sheet-provenance pair (expected SHEET=DIR): {item!r}")
                continue
            if sheet_key in strict_pairs:
                problems.append(f"duplicate --sheet-provenance sheet path: {sheet_key!r}")
                continue
            strict_pairs[sheet_key] = session_dir
        sheet_paths = list(args.adjudications)
        if len(set(sheet_paths)) != len(sheet_paths):
            problems.append("strict provenance binding rejects duplicate --adjudications sheet paths")
        elif strict_pairs and set(strict_pairs) != set(sheet_paths):
            problems.append(
                "strict provenance binding requires exactly one --sheet-provenance pair per --adjudications sheet"
            )
    if problems:
        if bound is not None:
            return execution.refuse("; ".join(problems[:30]))
        for problem in problems[:30]:
            print(f"track-a adjudication: {problem}", file=sys.stderr)
        if len(problems) > 30:
            print(f"track-a adjudication: {len(problems) - 30} additional problem(s) omitted", file=sys.stderr)
        return 2

    # Verify-first strict provenance binding: every adjudication sheet's exact
    # bytes must be the terminal artifact of a sealed I1 intake session before
    # any score output is written. An unbound sheet exits nonzero and no report
    # is written or modified — never write-then-delete. Blinded-stage sheets
    # are upstream inputs to the adjudication sheets (carryover-pinned by
    # byte digest) and are intentionally not bound themselves.
    sheet_bindings: dict[str, dict[str, str | None]] = {}
    if strict_pairs or bound is not None:
        by_path = {entry[0]: reviewer for reviewer, entry in adjudications.items()}
        sources = args.adjudications if bound is not None else sorted(strict_pairs)
        for index, raw in enumerate(sources):
            path = Path(raw)
            reviewer = by_path[path]
            # Read-once byte identity closure: the bytes verified here are the
            # exact bytes object already parsed for validation and scored below,
            # so a swapped-on-disk file cannot bind stale verified bytes.
            verdict = bound.sheets[index].verdict if bound is not None else sheet_provenance.verify_sheet_provenance(
                sheet_bytes=adjudication_bytes[raw],
                session_dir=Path(strict_pairs[raw]).expanduser(),
            )
            if verdict["verdict"] != "bound":
                print(
                    f"track-a adjudication: strict provenance binding unbound for {path}: {verdict['failure_reason']}",
                    file=sys.stderr,
                )
                return 2
            sheet_bindings[reviewer] = {
                "verdict_artifact_sha256": hashlib.sha256(sheet_provenance.verdict_canonical_bytes(verdict)).hexdigest(),
                "intake_session_id": verdict["intake_session_id"],
            }

    primary_adjudication = adjudications[primary][1]
    finding_counts = {label: 0 for label in sorted(VALID_FINDING_ADJUDICATION)}
    finding_total = 0
    for packet in primary_adjudication["packets"]:
        for finding in packet["machine_findings"]:
            finding_counts[finding["adjudication"]] += 1
            finding_total += 1
    decisive = finding_counts["confirmed_defect"] + finding_counts["not_a_defect"]
    false_positive_rate = None if decisive == 0 else finding_counts["not_a_defect"] / decisive
    confirmed_precision = None if decisive == 0 else finding_counts["confirmed_defect"] / decisive

    missed_counts = {label: 0 for label in sorted(VALID_MISSED_DISPOSITION)}
    for packet in primary_adjudication["packets"]:
        for defect in packet["blinded_defects"]:
            if defect["in_scope"] is True:
                missed_counts[defect["machine_visibility"]] += 1
    visibility_decisive = missed_counts["machine_detected"] + missed_counts["machine_missed"]
    detection_of_human_reports = None if visibility_decisive == 0 else missed_counts["machine_detected"] / visibility_decisive

    unit_count = manifest["review_unit_count"]
    primary_blinded = blinded[primary][1]
    covered_units = len(primary_blinded["packets"])
    durations = sorted(float(row["review_duration_seconds"]) for row in primary_blinded["packets"])
    p90_index = max(0, (9 * len(durations) + 9) // 10 - 1)
    duration_metrics = {
        "median_seconds": statistics.median(durations),
        "p90_seconds_nearest_rank": durations[p90_index],
        "total_seconds": sum(durations),
    }
    agreement_total = 0
    agreement_same = 0
    if len(adjudications) >= 2:
        labels_by_reviewer = []
        for _reviewer, (_, sheet, _) in sorted(adjudications.items()):
            labels = {}
            for packet in sheet["packets"]:
                for finding in packet["machine_findings"]:
                    labels[finding["fingerprint"]] = finding["adjudication"]
            labels_by_reviewer.append(labels)
        for left_index, left in enumerate(labels_by_reviewer):
            for right in labels_by_reviewer[left_index + 1 :]:
                for fingerprint, label in left.items():
                    if fingerprint in right:
                        agreement_total += 1
                        agreement_same += int(right[fingerprint] == label)
    inter_rater = {
        "independent_reviewer_count": len(adjudications),
        "machine_finding_label_comparisons": agreement_total,
        "machine_finding_label_raw_agreement": None if agreement_total == 0 else agreement_same / agreement_total,
        "raw_agreement_scope": "all unordered reviewer pairs over machine-finding adjudication labels only",
    }
    score_doc = {
        "schema": SCHEMA_SCORE,
        "status": "measured",
        "primary_reviewer_id": primary,
        "review_unit_count": unit_count,
        "blinded_units_covered_by_primary": covered_units,
        "review_duration_metrics": duration_metrics,
        "machine_positive_rows": finding_total,
        "positive_adjudication_counts": finding_counts,
        "decisive_positive_adjudications": decisive,
        "human_attested_false_positive_rate": false_positive_rate,
        "human_attested_positive_precision": confirmed_precision,
        "blinded_defect_visibility_counts": missed_counts,
        "machine_detection_rate_of_primary_human_defect_reports": detection_of_human_reports,
        "inter_rater": inter_rater,
        "digest_pins": {
            "manifest_sha256": manifest_digest,
            "answer_key_sha256": sha256_bytes(answer_bytes) if bound is not None else sha256_file(answer_path),
            "blinded_verdicts": {reviewer: entry[2] for reviewer, entry in sorted(blinded.items())},
            "finding_adjudications": {reviewer: entry[2] for reviewer, entry in sorted(adjudications.items())},
        },
        "provenance_binding": {
            "mode": "strict" if strict_pairs or bound is not None else "unbound",
            "sheets": sheet_bindings,
            "boundary": PROVENANCE_BINDING_BOUNDARY,
        },
        "boundary": (
            "Measured means only that the pre-registered human adjudication protocol was completed for this finite pinned cohort. "
            "Rates are human-attested finite-cohort measurements, not universal detector accuracy, proof of upstream correctness, "
            "proof of defect absence, adequacy, approval, or production acceptance. Missed-defect detection is measured only "
            "against defects reported by the primary blinded reviewer inside the declared review scope."
        ),
    }
    if finding_total != manifest["machine_positive_row_count"]:
        score_doc["status"] = "not-measurable"
        score_doc["not_measurable_reason"] = "adjudicated machine positive row count does not match manifest"
    if bound is not None:
        if score_doc["status"] != "measured":
            return execution.refuse("scorer did not measure the complete plan inventory")
        score_doc["execution_binding"] = bound.binding()
        return bound.finish(canonical_bytes(score_doc))
    out = Path(args.output)
    if strict_pairs:
        # Strict provenance-binding mode is write-once evidence: a differing
        # pre-existing score output is never overwritten; only a byte-identical
        # collision is tolerated. No write-then-delete.
        out.parent.mkdir(parents=True, exist_ok=True)
        try:
            evidence_containment.write_bytes_once_or_identical(out, canonical_bytes(score_doc), private=True)
        except (evidence_containment.OverwriteConflict, evidence_containment.SymlinkTargetRefused, OSError) as exc:
            print(f"track-a adjudication: cannot write score output: {exc}", file=sys.stderr)
            return 2
    else:
        write_private_json(out, score_doc)
    print(json.dumps({"status": score_doc["status"], "output": str(out)}, sort_keys=True))
    return 0 if score_doc["status"] == "measured" else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate-packets")
    gen.add_argument("--proof-dir", required=True)
    gen.add_argument("--repo-source", action="append", required=True, help="owner/repo=/path/to/checkout")
    gen.add_argument("--output-dir", required=True)
    gen.add_argument("--salt", required=True)
    gen.set_defaults(func=generate_packets)

    adj = sub.add_parser("generate-adjudication-template")
    adj.add_argument("--coordinator-dir", required=True)
    adj.add_argument("--blinded-verdicts", required=True)
    adj.add_argument("--output", required=True)
    adj.set_defaults(func=generate_adjudication_template)

    sc = sub.add_parser("score")
    sc.add_argument("--coordinator-dir", required=True)
    sc.add_argument("--primary-reviewer", required=True)
    sc.add_argument("--blinded-verdicts", action="append", required=True)
    sc.add_argument("--adjudications", action="append", required=True)
    sc.add_argument(
        "--sheet-provenance",
        action="append",
        default=None,
        metavar="SHEET=DIR",
        help="Opt-in strict provenance binding: bind each adjudication sheet path (exactly as passed to "
        "--adjudications) to a sealed I1 intake session directory. Requires exactly one pair per "
        "--adjudications sheet; an unbound sheet exits nonzero and no score output is written.",
    )
    sc.add_argument("--output", required=True)
    execution.add_arguments(sc)
    sc.set_defaults(func=score)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
