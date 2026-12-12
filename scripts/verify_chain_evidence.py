#!/usr/bin/env python3
"""Independently verify links in a mumei-demo chain-evidence directory."""
from __future__ import annotations

import argparse
import hashlib
import json
import urllib.error
import urllib.request
from datetime import datetime
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import (  # noqa: E402
    check_execution_chain,
    evidence_containment,
    run_contract_bench,
    run_machine_tv_bench,
    sigsum_verify,
    sigsum_witness,
    verify_ci_evidence_pack,
    tsa_witness,
)

CHAIN_EVIDENCE_SCHEMA = "mumei-demo.chain-evidence/v4"
CHECK_SCHEMA = "mumei-demo.chain-evidence-check/v7"
VERIFY_MANIFEST_SCHEMA = "mumei.bundle-verification/v1"
VERIFY_RESULT_SCHEMA = "mumei.bundle-verification-result/v1"
MACHINE_TV_SCHEMAS = {
    "mumei.native-evidence-acceptance/v1",
    "mumei.native-evidence-acceptance/v2",
}
BENCH_CASE = "GO01-D02"

REQUIRED_ARTIFACTS = (
    "chain.mm",
    "chain.proof.json",
    "execution-log.jsonl",
    "bundle/native-bundle.json",
    "bundle/proof-cert.json",
    "bundle/program.ll",
    "bundle/program.o",
    "bundle/program",
    "evidence.json",
    "verify-result.json",
    "machine-tv.json",
    "audit-reference.mm",
    "audit-pack/manifest.json",
    "bench/machine_tv_bench.json",
    "bench/case.mm",
    "bench/bundle/native-bundle.json",
    "bench/bundle/proof-cert.json",
    "bench/bundle/program.ll",
    "bench/bundle/program.o",
    "bench/bundle/program",
)

LINKS_NOT_ESTABLISHED = [
    "execution_log_verdict_not_bound_to_certificate",
    "external_and_bundle_certificate_hashes_differ_join_is_atom_content_hash",
    "build_id_trusted_from_manifest_channel",
    "verify_result_descriptor_unsigned_bound_by_digests_and_replay",
    "native_bundle_commands_not_in_execution_log",
    "machine_tv_descriptor_unsigned_in_this_slice",
    "bench_build_id_not_reproducible_checked_against_retained_bundle_only",
    "bench_chain_covers_one_retained_case_not_the_full_corpus",
    "bench_case_independent_of_chain_source_joined_by_artifact_map_only",
    "audit_findings_joined_by_function_name_not_host_semantic_equivalence",
    "witnessing_weak_ci_anchored_retention_and_force_push_limited",
    "tsa_witness_time_only_no_fork_resistance",
]

WITNESS_ARTIFACT = "witness.json"
TSA_METADATA_ARTIFACT = tsa_witness.TSA_METADATA_FILE
TSA_TOKEN_ARTIFACT = tsa_witness.TSA_TOKEN_FILE
WITNESS_SCHEMA = "mumei-demo.chain-witness/v1"
SIGSUM_METADATA_ARTIFACT = sigsum_witness.SIGSUM_METADATA_FILE
SIGSUM_PROOF_ARTIFACT = sigsum_witness.SIGSUM_PROOF_FILE
# Publication key set for a github-actions-run witness binding.
_WITNESS_PUBLICATION_KEYS = {
    "kind",
    "repository",
    "run_id",
    "run_attempt",
    "commit_sha",
    "workflow",
    "server_url",
}

_META_KEYS = {"schema_version", "producer", "artifacts", "claims", "links_not_established"}
_CLAIM_KEYS = {
    "source_sha256",
    "certificate_hash",
    "bundle_certificate_hash",
    "build_id",
    "chain_head",
}
_REPLAY_FILES = (
    "chain.mm",
    "chain.proof.json",
    "bundle/native-bundle.json",
    "bundle/proof-cert.json",
    "bundle/program.ll",
    "bundle/program.o",
    "bundle/program",
    "evidence.json",
    "audit-reference.mm",
    "bench/case.mm",
    "bench/bundle/native-bundle.json",
    "bench/bundle/proof-cert.json",
    "bench/bundle/program.ll",
    "bench/bundle/program.o",
    "bench/bundle/program",
)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write_replay_manifest(path: Path, payload: bytes) -> str | None:
    """Write the canonical replay manifest with trusted-child write closure.

    The replay manifest lives in the replay scratch root where verify-cert
    children execute, so a child can pre-create ``manifest.json`` as a
    symlink or nonregular before the parent writes. Exclusive no-follow
    creation refuses anything pre-planted: zero bytes are written through a
    child-controlled redirection. Returns None on success, otherwise a
    detail string — the replay check fails closed, never writes through.
    """
    try:
        evidence_containment.atomic_write_bytes(path, payload)
    except (evidence_containment.OverwriteConflict, evidence_containment.SymlinkTargetRefused) as exc:
        return f"replay manifest path is contaminated: {exc}"
    except OSError as exc:
        return f"could not write canonical replay manifest: {type(exc).__name__}"
    return None


def canonical_verify_manifest(build_id: str, evidence_sha256: str) -> bytes:
    return (
        json.dumps(
            {
                "schema_version": "mumei.bundle-verification/v1",
                "bundle": "bundle",
                "source": "chain.mm",
                "expected_build_id": build_id,
                "evidence": "evidence.json",
                "evidence_sha256": evidence_sha256,
            },
            indent=2,
            ensure_ascii=False,
        )
        + "\n"
    ).encode("utf-8")


def _valid_digest(value: object) -> bool:
    return (
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
    )


def _resolve_root(value: Path) -> tuple[Path | None, str | None]:
    if value.is_symlink() or not value.is_dir():
        return None, "directory is missing, symlinked, or not a directory"
    return value.resolve(), None


def _regular_file(root: Path | None, relative: object) -> tuple[Path | None, str | None]:
    if root is None:
        return None, "evidence directory is unavailable"
    if not isinstance(relative, str) or not relative or "\\" in relative:
        return None, "path is not a canonical relative path"
    pure = PurePosixPath(relative)
    if (
        pure.is_absolute()
        or pure.as_posix() != relative
        or not pure.parts
        or any(part in {"", ".", ".."} for part in pure.parts)
    ):
        return None, "path is not a canonical relative path"

    path = root
    for index, part in enumerate(pure.parts):
        path = path / part
        try:
            mode = path.lstat().st_mode
        except OSError:
            return None, f"file is missing or unreadable: {relative}"
        if stat.S_ISLNK(mode):
            return None, f"path contains a symlink: {relative}"
        if index < len(pure.parts) - 1 and not stat.S_ISDIR(mode):
            return None, f"path component is not a directory: {relative}"
        if index == len(pure.parts) - 1 and not stat.S_ISREG(mode):
            return None, f"path is not a regular file: {relative}"
    return path, None


def _read_bytes(root: Path | None, relative: str) -> tuple[bytes | None, str | None]:
    path, error = _regular_file(root, relative)
    if path is None:
        return None, error
    try:
        return path.read_bytes(), None
    except OSError:
        return None, f"file is unreadable: {relative}"


def _read_json(root: Path | None, relative: str) -> tuple[dict[str, Any] | None, str | None]:
    raw, error = _read_bytes(root, relative)
    if raw is None:
        return None, error
    try:
        value = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None, f"file is not valid JSON: {relative}"
    if not isinstance(value, dict):
        return None, f"JSON value is not an object: {relative}"
    return value, None


def _metadata(root: Path | None) -> tuple[dict[str, Any] | None, str | None]:
    return _read_json(root, "chain-evidence.json")


def _directory_closed_world_problems(root: Path) -> list[str]:
    optional = {"chain-evidence.json", WITNESS_ARTIFACT, TSA_METADATA_ARTIFACT, TSA_TOKEN_ARTIFACT}
    allowed_files = set(REQUIRED_ARTIFACTS) | optional
    allowed_directories = {"audit-pack"}
    for relative in REQUIRED_ARTIFACTS:
        if relative.startswith("audit-pack/"):
            continue
        parts = PurePosixPath(relative).parts
        allowed_directories.update(
            PurePosixPath(*parts[:length]).as_posix()
            for length in range(1, len(parts))
        )

    problems: list[str] = []

    def onerror(error: OSError) -> None:
        path = Path(error.filename) if error.filename else root
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            relative = "."
        problems.append(f"could not enumerate directory: {relative}")

    for current, dirnames, filenames in os.walk(
        root,
        topdown=True,
        onerror=onerror,
        followlinks=False,
    ):
        current_path = Path(current)
        for name in dirnames:
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            try:
                mode = path.lstat().st_mode
            except OSError:
                problems.append(f"could not inspect entry: {relative}")
                continue
            if stat.S_ISLNK(mode):
                problems.append(f"unexpected symlink: {relative}")
            elif not stat.S_ISDIR(mode):
                problems.append(f"unexpected non-directory entry: {relative}")
            elif (
                relative not in allowed_directories
                and not relative.startswith("audit-pack/")
            ):
                problems.append(f"unexpected extra directory: {relative}")

        for name in filenames:
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            try:
                mode = path.lstat().st_mode
            except OSError:
                problems.append(f"could not inspect entry: {relative}")
                continue
            if stat.S_ISLNK(mode):
                problems.append(f"unexpected symlink: {relative}")
            elif not stat.S_ISREG(mode):
                problems.append(f"unexpected non-regular file: {relative}")
            elif (
                relative not in allowed_files
                and not relative.startswith("audit-pack/")
            ):
                problems.append(f"unexpected extra file: {relative}")

    return sorted(problems)


def _check_artifact_digests(root: Path | None) -> tuple[bool, str]:
    if root is None:
        return False, "evidence directory is unavailable"
    directory_problems = _directory_closed_world_problems(root)
    metadata, error = _metadata(root)
    if metadata is None:
        problems = directory_problems
        problems.append(error or "chain-evidence.json is unavailable")
        return False, "; ".join(problems)

    problems = directory_problems
    if set(metadata) != _META_KEYS:
        problems.append("chain-evidence.json has unexpected or missing fields")
    if metadata.get("schema_version") != CHAIN_EVIDENCE_SCHEMA:
        problems.append(f"schema_version must be {CHAIN_EVIDENCE_SCHEMA}")
    producer = metadata.get("producer")
    if not isinstance(producer, dict) or set(producer) != {"verifier"} or not isinstance(
        producer.get("verifier"), str
    ) or not producer["verifier"]:
        problems.append("producer must contain only a non-empty verifier string")
    claims = metadata.get("claims")
    if not isinstance(claims, dict) or set(claims) != _CLAIM_KEYS:
        problems.append("claims has unexpected or missing fields")
    elif any(not _valid_digest(claims.get(key)) for key in _CLAIM_KEYS):
        problems.append("claims contains a value that is not a lowercase SHA-256 digest")
    if metadata.get("links_not_established") != LINKS_NOT_ESTABLISHED:
        problems.append("links_not_established does not match the verifier's fixed list")

    artifacts = metadata.get("artifacts")
    if not isinstance(artifacts, dict):
        problems.append("artifacts must be an object")
        return False, "; ".join(problems)
    artifact_paths = set(artifacts)
    required = set(REQUIRED_ARTIFACTS)
    witness_present = (root / WITNESS_ARTIFACT).is_file() if root is not None else False
    tsa_present = (root / TSA_METADATA_ARTIFACT).is_file() if root is not None else False
    allowed = required | ({WITNESS_ARTIFACT} if witness_present else set())
    if tsa_present:
        allowed |= {TSA_METADATA_ARTIFACT, TSA_TOKEN_ARTIFACT}
    if artifact_paths != allowed or not required.issubset(artifact_paths):
        problems.append("artifact path set does not match the required closed-world set")

    for relative, expected in artifacts.items():
        if not isinstance(relative, str):
            problems.append("artifact path is not a string")
            continue
        path, path_error = _regular_file(root, relative)
        if path is None:
            problems.append(path_error or f"invalid artifact path: {relative}")
            continue
        if not _valid_digest(expected):
            problems.append(f"artifact digest is not lowercase SHA-256: {relative}")
            continue
        try:
            actual = _sha256(path.read_bytes())
        except OSError:
            problems.append(f"artifact is unreadable: {relative}")
            continue
        if actual != expected:
            problems.append(f"artifact digest mismatch: {relative}")

    return not problems, "; ".join(problems) if problems else "all required artifact digests match"


def _check_execution_chain(root: Path | None) -> tuple[bool, str]:
    metadata, meta_error = _metadata(root)
    if metadata is None:
        return False, meta_error or "chain-evidence.json is unavailable"
    chain_path, chain_error = _regular_file(root, "execution-log.jsonl")
    source_bytes, source_error = _read_bytes(root, "chain.mm")
    if chain_path is None or source_bytes is None:
        return False, chain_error or source_error or "execution-chain inputs are unavailable"
    try:
        records, load_problems = check_execution_chain.load_chain(chain_path)
    except OSError:
        return False, "execution log is unreadable"
    head, fold_problems = check_execution_chain.verify_chain(records)
    problems = load_problems + fold_problems
    claims = metadata.get("claims")
    claimed_head = claims.get("chain_head") if isinstance(claims, dict) else None
    if head != claimed_head:
        problems.append("recomputed chain head does not match claims.chain_head")
    source_digest = _sha256(source_bytes)
    if source_digest not in {record.get("input_digest") for record in records}:
        problems.append("chain.mm digest is not a member of the execution log")
    return not problems, "; ".join(problems) if problems else "execution chain is consistent and contains chain.mm"


def _certificate_pairs(certificate: dict[str, Any], label: str) -> tuple[set[tuple[str, str]], list[str]]:
    problems: list[str] = []
    if certificate.get("all_verified") is not True:
        problems.append(f"{label} all_verified is not true")
    atoms = certificate.get("atoms")
    if not isinstance(atoms, list):
        return set(), problems + [f"{label} atoms is not a list"]
    pairs: set[tuple[str, str]] = set()
    for index, atom in enumerate(atoms):
        if not isinstance(atom, dict):
            problems.append(f"{label} atom {index} is not an object")
            continue
        if atom.get("status") != "verified" or atom.get("z3_check_result") != "unsat":
            problems.append(f"{label} atom {index} is not verified with an unsat result")
        name, content_hash = atom.get("name"), atom.get("content_hash")
        if not isinstance(name, str) or not isinstance(content_hash, str):
            problems.append(f"{label} atom {index} lacks name/content_hash")
            continue
        pairs.add((name, content_hash))
    return pairs, problems


def _check_certificate_source(root: Path | None) -> tuple[bool, str]:
    external, external_error = _read_json(root, "chain.proof.json")
    bundled, bundled_error = _read_json(root, "bundle/proof-cert.json")
    record, record_error = _read_json(root, "bundle/native-bundle.json")
    metadata, metadata_error = _metadata(root)
    if any(value is None for value in (external, bundled, record, metadata)):
        return False, "; ".join(
            error
            for value, error in (
                (external, external_error),
                (bundled, bundled_error),
                (record, record_error),
                (metadata, metadata_error),
            )
            if value is None and error
        )

    external_pairs, problems = _certificate_pairs(external, "external certificate")
    bundle_pairs, bundle_problems = _certificate_pairs(bundled, "bundle certificate")
    problems.extend(bundle_problems)
    source = record.get("source")
    atoms = source.get("atoms") if isinstance(source, dict) else None
    if not isinstance(atoms, dict):
        source_pairs: set[tuple[str, str]] = set()
        problems.append("bundle record source.atoms is not an object")
    else:
        source_pairs = set()
        for name, atom in atoms.items():
            if not isinstance(name, str) or not isinstance(atom, dict) or not isinstance(
                atom.get("atom_content_hash"), str
            ):
                problems.append("bundle record contains a malformed source atom")
                continue
            source_pairs.add((name, atom["atom_content_hash"]))
    if external_pairs != bundle_pairs or bundle_pairs != source_pairs:
        problems.append("certificate and bundle source atom content hashes do not match")

    claims = metadata.get("claims")
    if not isinstance(claims, dict):
        problems.append("chain-evidence claims are unavailable")
    else:
        if claims.get("certificate_hash") != external.get("certificate_hash"):
            problems.append("claims.certificate_hash does not match chain.proof.json")
        if claims.get("bundle_certificate_hash") != bundled.get("certificate_hash"):
            problems.append("claims.bundle_certificate_hash does not match bundle/proof-cert.json")
    return not problems, "; ".join(problems) if problems else "both certificates and bundle source share atom content hashes"


def _check_bundle_source(root: Path | None) -> tuple[bool, str]:
    source_bytes, source_error = _read_bytes(root, "chain.mm")
    record, record_error = _read_json(root, "bundle/native-bundle.json")
    metadata, metadata_error = _metadata(root)
    if source_bytes is None or record is None or metadata is None:
        return False, "; ".join(
            error
            for value, error in (
                (source_bytes, source_error),
                (record, record_error),
                (metadata, metadata_error),
            )
            if value is None and error
        )
    source_record = record.get("source")
    record_digest = source_record.get("source_sha256") if isinstance(source_record, dict) else None
    actual = _sha256(source_bytes)
    claims = metadata.get("claims")
    claimed = claims.get("source_sha256") if isinstance(claims, dict) else None
    ok = record_digest == actual and claimed == actual
    return ok, "source bytes match the bundle record and claimed source digest" if ok else "source digest does not match the bundle record/claim"


def _record_member_problems(
    root: Path | None,
    record: dict[str, Any],
    bundle_directory: str,
) -> list[str]:
    files = record.get("files")
    if not isinstance(files, dict):
        return ["bundle record files is not an object"]
    mapping = {
        "llvm_ir": "program.ll",
        "object": "program.o",
        "certificate": "proof-cert.json",
        "executable": "program",
    }
    problems: list[str] = []
    if set(files) != set(mapping):
        problems.append("bundle record files keys do not match the bundle members")
    for field, member in mapping.items():
        relative = (PurePosixPath(bundle_directory) / member).as_posix()
        entry = files.get(field)
        raw, file_error = _read_bytes(root, relative)
        if not isinstance(entry, dict) or raw is None:
            problems.append(file_error or f"record.files.{field} is malformed")
        elif entry.get("sha256") != _sha256(raw):
            problems.append(f"record.files.{field}.sha256 does not match {relative}")
    return problems


def _check_bundle_members(root: Path | None) -> tuple[bool, str]:
    record, error = _read_json(root, "bundle/native-bundle.json")
    if record is None:
        return False, error or "bundle record is unavailable"
    problems = _record_member_problems(root, record, "bundle")
    return not problems, "; ".join(problems) if problems else "all bundle member digests match the record"


def _check_build_id(root: Path | None) -> tuple[bool, str]:
    record_bytes, record_error = _read_bytes(root, "bundle/native-bundle.json")
    metadata, metadata_error = _metadata(root)
    evidence, evidence_error = _read_json(root, "evidence.json")
    verify_result, verify_result_error = _read_json(root, "verify-result.json")
    machine_tv, machine_error = _read_json(root, "machine-tv.json")
    items = (
        (record_bytes, record_error),
        (metadata, metadata_error),
        (evidence, evidence_error),
        (verify_result, verify_result_error),
        (machine_tv, machine_error),
    )
    if any(value is None for value, _ in items):
        return False, "; ".join(error for value, error in items if value is None and error)
    build_id = _sha256(record_bytes)
    claims = metadata.get("claims")
    claimed = claims.get("build_id") if isinstance(claims, dict) else None
    inputs = verify_result.get("inputs")
    verify_record_digest = inputs.get("record_sha256") if isinstance(inputs, dict) else None
    values = {
        "record": build_id,
        "claims": claimed,
        "verify-result": verify_record_digest,
        "evidence": evidence.get("build_id"),
        "machine-tv": machine_tv.get("build_id"),
    }
    mismatches = [name for name, value in values.items() if value != build_id]
    return (
        not mismatches,
        "all build_id values match the native-bundle.json digest"
        if not mismatches
        else f"build_id mismatch across {', '.join(mismatches)}",
    )


def _check_verify_inputs(root: Path | None) -> tuple[bool, str]:
    result, result_error = _read_json(root, "verify-result.json")
    if result is None:
        return False, result_error or "verify result is unavailable"
    if "inputs" not in result:
        return False, "verify-result.inputs is missing; this is a pre-#1600 verifier without consumed-input digests"
    inputs = result["inputs"]
    if not isinstance(inputs, dict):
        return False, "verify-result.inputs is not an object"

    problems: list[str] = []
    expected_keys = {
        "manifest_sha256",
        "record_sha256",
        "components",
        "source_sha256",
        "evidence_sha256",
    }
    if set(inputs) != expected_keys:
        missing = sorted(expected_keys - set(inputs))
        extra = sorted(set(inputs) - expected_keys)
        detail = []
        if missing:
            detail.append(f"missing {', '.join(missing)}")
        if extra:
            detail.append(f"unexpected {', '.join(extra)}")
        problems.append(f"verify-result.inputs keys mismatch ({'; '.join(detail)})")

    record_bytes, record_error = _read_bytes(root, "bundle/native-bundle.json")
    source_bytes, source_error = _read_bytes(root, "chain.mm")
    evidence_bytes, evidence_error = _read_bytes(root, "evidence.json")
    record_digest = _sha256(record_bytes) if record_bytes is not None else None
    source_digest = _sha256(source_bytes) if source_bytes is not None else None
    evidence_digest = _sha256(evidence_bytes) if evidence_bytes is not None else None
    if record_error:
        problems.append(f"cannot recompute inputs.record_sha256: {record_error}")
    if source_error:
        problems.append(f"cannot recompute inputs.source_sha256: {source_error}")
    if evidence_error:
        problems.append(f"cannot recompute inputs.evidence_sha256: {evidence_error}")

    for field, expected in (
        ("record_sha256", record_digest),
        ("source_sha256", source_digest),
        ("evidence_sha256", evidence_digest),
    ):
        if inputs.get(field) != expected:
            problems.append(f"inputs.{field} does not match the corresponding file digest")

    expected_components: dict[str, str | None] = {}
    for name, relative in (
        ("program.ll", "bundle/program.ll"),
        ("program.o", "bundle/program.o"),
        ("proof-cert.json", "bundle/proof-cert.json"),
        ("program", "bundle/program"),
    ):
        raw, error = _read_bytes(root, relative)
        expected_components[name] = _sha256(raw) if raw is not None else None
        if error:
            problems.append(f"cannot recompute inputs.components.{name}: {error}")

    components = inputs.get("components")
    if not isinstance(components, dict):
        problems.append("inputs.components is not an object")
    else:
        if set(components) != set(expected_components):
            missing = sorted(set(expected_components) - set(components))
            extra = sorted(set(components) - set(expected_components))
            detail = []
            if missing:
                detail.append(f"missing {', '.join(missing)}")
            if extra:
                detail.append(f"unexpected {', '.join(extra)}")
            problems.append(f"inputs.components keys mismatch ({'; '.join(detail)})")
        for name, expected in expected_components.items():
            if components.get(name) != expected:
                problems.append(f"inputs.components.{name} does not match its bundle file digest")

    manifest_digest = None
    if record_digest is not None and evidence_digest is not None:
        manifest_digest = _sha256(canonical_verify_manifest(record_digest, evidence_digest))
    if inputs.get("manifest_sha256") != manifest_digest:
        problems.append("inputs.manifest_sha256 does not match the canonical manifest digest")

    return (
        not problems,
        "; ".join(problems)
        if problems
        else "all verify-result inputs match the consumed files and canonical manifest",
    )


def _check_verify_verdict(root: Path | None) -> tuple[bool, str]:
    result, error = _read_json(root, "verify-result.json")
    if result is None:
        return False, error or "verify result is unavailable"
    if result.get("schema_version") != VERIFY_RESULT_SCHEMA or result.get("verdict") != "accepted":
        return False, "verify result schema or verdict is not accepted"
    layers = result.get("layers")
    if not isinstance(layers, list):
        return False, "verify result layers is not a list"
    statuses: dict[str, str] = {}
    for layer in layers:
        if isinstance(layer, dict) and isinstance(layer.get("layer"), str):
            statuses[layer["layer"]] = layer.get("status")
    required = {"source", "llvm", "artifact", "evidence"}
    if not required.issubset(statuses) or any(statuses.get(name) != "passed" for name in required):
        return False, "source, llvm, artifact, and evidence layers are not all passed"
    return True, "accepted verify result has all four required layers passed"


def _check_machine_tv(root: Path | None) -> tuple[bool, str]:
    machine_tv, machine_error = _read_json(root, "machine-tv.json")
    record, record_error = _read_json(root, "bundle/native-bundle.json")
    object_bytes, object_error = _read_bytes(root, "bundle/program.o")
    llvm_bytes, llvm_error = _read_bytes(root, "bundle/program.ll")
    if any(value is None for value in (machine_tv, record, object_bytes, llvm_bytes)):
        return False, "; ".join(
            error
            for value, error in (
                (machine_tv, machine_error),
                (record, record_error),
                (object_bytes, object_error),
                (llvm_bytes, llvm_error),
            )
            if value is None and error
        )
    files = record.get("files")
    if (
        machine_tv.get("schema_version") not in MACHINE_TV_SCHEMAS
        or machine_tv.get("accepted") is not True
        or not isinstance(files, dict)
        or not isinstance(files.get("object"), dict)
        or not isinstance(files.get("llvm_ir"), dict)
    ):
        return False, "machine-TV schema/acceptance or bundle member entries are invalid"
    ok = (
        machine_tv.get("object_sha256") == files["object"].get("sha256")
        and machine_tv.get("llvm_sha256") == files["llvm_ir"].get("sha256")
        and machine_tv.get("object_sha256") == _sha256(object_bytes)
        and machine_tv.get("llvm_sha256") == _sha256(llvm_bytes)
    )
    return ok, "accepted machine-TV descriptor matches the bundle object and LLVM digests" if ok else "machine-TV member digests do not match the bundle record"


def _check_audit_pack(root: Path | None) -> tuple[bool, str]:
    if root is None:
        return False, "evidence directory is unavailable"
    pack_root = root / "audit-pack"
    if pack_root.is_symlink():
        return False, "audit pack root must not be a symlink"
    try:
        verify_ci_evidence_pack.verify_evidence_pack(pack_root)
    except Exception as exc:
        return False, str(exc) or type(exc).__name__
    return True, "audit evidence pack passed structural verification"


def _check_audit_build_id(root: Path | None) -> tuple[bool, str]:
    """Audit pack ↔ native bundle build join.

    The pack carries a copy of the pipeline's native-bundle record as a
    closed-world exception. Byte equality with the chain's own digest-covered
    bundle record is the join: the audit evidence and the machine-verified
    bundle are bound to the same build context. Absence of the copy is a
    failure in the chain-evidence context — the producer always includes it
    — even though the generic pack verifier tolerates absence elsewhere.
    """
    pack_copy, pack_error = _read_bytes(root, "audit-pack/native-bundle.json")
    chain_record, chain_error = _read_bytes(root, "bundle/native-bundle.json")
    if pack_copy is None or chain_record is None:
        return False, "; ".join(
            error
            for value, error in ((pack_copy, pack_error), (chain_record, chain_error))
            if value is None and error
        )
    if pack_copy != chain_record:
        return False, "audit pack bundle record copy does not match the chain bundle record"
    return True, "audit pack bundle record copy matches the chain bundle record"


def _check_audit_reference(root: Path | None) -> tuple[bool, str]:
    reference_bytes, reference_error = _read_bytes(root, "audit-reference.mm")
    manifest, manifest_error = _read_json(root, "audit-pack/manifest.json")
    log_path, log_error = _regular_file(root, "audit-pack/execution-log.jsonl")
    reference_certificate, reference_certificate_error = _read_json(
        root,
        "audit-pack/reference.proof.json",
    )
    chain_certificate, chain_certificate_error = _read_json(root, "chain.proof.json")
    bundle_certificate, bundle_certificate_error = _read_json(root, "bundle/proof-cert.json")
    record, record_error = _read_json(root, "bundle/native-bundle.json")
    required = (
        (reference_bytes, reference_error),
        (manifest, manifest_error),
        (log_path, log_error),
        (reference_certificate, reference_certificate_error),
        (chain_certificate, chain_certificate_error),
        (bundle_certificate, bundle_certificate_error),
        (record, record_error),
    )
    if any(value is None for value, _ in required):
        return False, "; ".join(error for value, error in required if value is None and error)

    problems: list[str] = []
    reference_digest = _sha256(reference_bytes)
    manifest_inputs = manifest.get("inputs")
    reference_input = (
        manifest_inputs.get("reference_contract")
        if isinstance(manifest_inputs, dict)
        else None
    )
    if not isinstance(reference_input, dict) or reference_input.get("sha256") != reference_digest:
        problems.append("audit reference digest does not match audit-pack manifest inputs.reference_contract.sha256")

    try:
        execution_records, load_problems = check_execution_chain.load_chain(log_path)
        _, fold_problems = check_execution_chain.verify_chain(execution_records)
    except OSError:
        execution_records, load_problems, fold_problems = [], ["audit-pack execution log is unreadable"], []
    if load_problems or fold_problems:
        problems.append(
            "audit-pack execution chain is inconsistent: "
            + "; ".join(load_problems + fold_problems)
        )
    if not any(record.get("input_digest") == reference_digest for record in execution_records):
        problems.append("audit reference digest is not an input_digest in the audit-pack execution log")

    reference_pairs, reference_problems = _certificate_pairs(
        reference_certificate,
        "audit reference certificate",
    )
    chain_pairs, chain_problems = _certificate_pairs(chain_certificate, "chain certificate")
    bundle_pairs, bundle_problems = _certificate_pairs(bundle_certificate, "bundle certificate")
    problems.extend(reference_problems)
    if not reference_pairs:
        problems.append("audit reference certificate contains no atom pairs")
    for label, pairs in (("chain certificate", chain_pairs), ("bundle certificate", bundle_pairs)):
        if reference_pairs - pairs:
            problems.append(f"audit reference atom pairs are not a subset of the {label}")
    problems.extend(chain_problems)
    problems.extend(bundle_problems)

    source = record.get("source")
    source_atoms = source.get("atoms") if isinstance(source, dict) else None
    if not isinstance(source_atoms, dict):
        problems.append("bundle record source.atoms is not an object")
    else:
        for name, content_hash in reference_pairs:
            atom = source_atoms.get(name)
            if not isinstance(atom, dict) or atom.get("atom_content_hash") != content_hash:
                problems.append(f"audit reference atom {name} does not match bundle source.atoms")

    return (
        not problems,
        "; ".join(problems)
        if problems
        else "audit reference digest, execution chain, certificates, and bundle atoms match",
    )


def _check_audit_candidate(root: Path | None) -> tuple[bool, str]:
    reference_certificate, certificate_error = _read_json(
        root,
        "audit-pack/reference.proof.json",
    )
    migration_plan, plan_error = _read_json(root, "audit-pack/migration_plan.json")
    if reference_certificate is None or migration_plan is None:
        return False, "; ".join(
            error
            for value, error in (
                (reference_certificate, certificate_error),
                (migration_plan, plan_error),
            )
            if value is None and error
        )

    atoms = reference_certificate.get("atoms")
    reference_names = {
        atom.get("name")
        for atom in atoms
        if isinstance(atom, dict) and isinstance(atom.get("name"), str)
    } if isinstance(atoms, list) else set()
    entries = migration_plan.get("entries")
    if not isinstance(entries, list):
        return False, "audit migration_plan.entries is not a list"
    candidate = any(
        isinstance(entry, dict)
        and entry.get("priority") == "high"
        and entry.get("function_name") in reference_names
        for entry in entries
    )
    return (
        candidate,
        "high-priority audit candidate matches a reference atom name"
        if candidate
        else "no high-priority audit candidate matches a reference atom name",
    )


@lru_cache(maxsize=1)

def _parse_rfc3339(value: object) -> "datetime | None":
    """Parse a strict RFC 3339 timestamp, or None. Unparseable timestamps
    are their own defect class — never ordering evidence either way."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return None
    return parsed


def _check_time_consistency(root: Path | None) -> tuple[bool, str]:
    """Cross-artifact declared-time consistency (CLOCK_AUTHENTICITY_POLICY.md).

    Producer-declared timestamps are claims, not evidence — but inconsistency
    is positive evidence of manipulation. Checks: execution-log monotonicity
    against chain order, strict RFC 3339 parseability everywhere, and the
    chain certificate not postdating the last execution that could have
    produced it (generation happens during the execution, the log entry is
    appended when it ends).
    """
    problems: list[str] = []
    chain_path, chain_error = _regular_file(root, "execution-log.jsonl")
    source_bytes, _ = _read_bytes(root, "chain.mm")
    if chain_path is None or source_bytes is None:
        return False, chain_error or "time-consistency inputs are unavailable"
    try:
        records, load_problems = check_execution_chain.load_chain(chain_path)
    except OSError:
        return False, "execution log is unreadable"
    if load_problems:
        return False, "; ".join(load_problems)
    previous = None
    inversions = 0
    unparseable = 0
    chain_mm_times: list = []
    source_digest = _sha256(source_bytes)
    for index, record in enumerate(records):
        moment = _parse_rfc3339(record.get("declared_at"))
        if moment is None:
            unparseable += 1
        else:
            if previous is not None and moment < previous:
                inversions += 1
            previous = moment
            if record.get("input_digest") == source_digest:
                chain_mm_times.append((index, moment))
    if inversions:
        problems.append(f"execution log declared times invert against chain order {inversions} time(s)")
    if unparseable:
        problems.append(f"{unparseable} execution log declared time(s) do not parse as strict RFC 3339")
    certificate, cert_error = _read_json(root, "chain.proof.json")
    if certificate is None:
        problems.append(cert_error or "chain.proof.json is unavailable")
    else:
        cert_time = _parse_rfc3339(certificate.get("timestamp"))
        if cert_time is None:
            problems.append("chain.proof.json timestamp does not parse as strict RFC 3339")
        elif chain_mm_times:
            # Certificate generation happens during the verify execution;
            # the log entry is appended when that execution ends, so in
            # honest evidence cert_time <= the producing entry's declared
            # time. The certificate postdating the last execution that
            # could have produced it is inconsistent — the reverse
            # (an older cert with later re-verifications) is not.
            latest = max(moment for _, moment in chain_mm_times)
            if cert_time > latest:
                problems.append(
                    "chain.proof.json timestamp postdates the last execution that could have produced it"
                )
    return not problems, "; ".join(problems) if problems else "declared times are consistent across artifacts"



def _check_witness_record(root: Path | None) -> tuple[bool, str]:
    """Weak external witness consistency (CLOCK_AUTHENTICITY_POLICY.md W2).

    The witness binds the chain head to a CI run identity. Absence is never
    a failure — it degrades the time-authenticity grade, and deleting the
    witness gains a forger nothing because absence never strengthens a
    claim. A present witness must be internally consistent: exact schema,
    the recomputed chain head, strict RFC 3339 production time not
    predating the chain it witnesses, and a well-formed publication.
    """
    witness, error = _read_json(root, WITNESS_ARTIFACT)
    if witness is None:
        return True, "absent: time-authenticity degraded to producer-declared only"
    problems: list[str] = []
    if set(witness) != {"schema", "chain_head", "produced_at", "publication"}:
        problems.append("witness has unexpected or missing fields")
    if witness.get("schema") != WITNESS_SCHEMA:
        problems.append(f"witness schema must be {WITNESS_SCHEMA}")
    chain_head = witness.get("chain_head")
    if not _valid_digest(chain_head):
        problems.append("witness chain_head is not a lowercase SHA-256 digest")
    else:
        chain_path, chain_error = _regular_file(root, "execution-log.jsonl")
        if chain_path is None:
            problems.append(chain_error or "execution log is unavailable")
        else:
            try:
                records, load_problems = check_execution_chain.load_chain(chain_path)
            except OSError:
                records, load_problems = [], ["execution log is unreadable"]
            if load_problems:
                problems.extend(load_problems)
            else:
                head, _ = check_execution_chain.verify_chain(records)
                if head != chain_head:
                    problems.append("witness chain_head does not match the recomputed chain head")
    produced_at = _parse_rfc3339(witness.get("produced_at"))
    if produced_at is None:
        problems.append("witness produced_at does not parse as strict RFC 3339")
    publication = witness.get("publication")
    if not isinstance(publication, dict) or set(publication) != _WITNESS_PUBLICATION_KEYS:
        problems.append("witness publication has unexpected or missing fields")
    else:
        if publication.get("kind") != "github-actions-run":
            problems.append("witness publication kind must be github-actions-run")
        repository = publication.get("repository")
        if not isinstance(repository, str) or repository.count("/") != 1:
            problems.append("witness publication repository must be owner/repo")
        for key in ("run_id", "run_attempt"):
            value = publication.get(key)
            if not isinstance(value, str) or not value.isdigit():
                problems.append(f"witness publication {key} must be decimal digits")
        commit_sha = publication.get("commit_sha")
        if not isinstance(commit_sha, str) or len(commit_sha) != 40 or any(
            c not in "0123456789abcdef" for c in commit_sha
        ):
            problems.append("witness publication commit_sha must be a lowercase hex sha")
        if not isinstance(publication.get("workflow"), str) or not publication["workflow"]:
            problems.append("witness publication workflow must be a non-empty string")
        server_url = publication.get("server_url")
        if not isinstance(server_url, str) or not server_url.startswith("https://"):
            problems.append("witness publication server_url must be an https URL")
    return not problems, "; ".join(problems) if problems else "witness record is internally consistent"


def _check_witness_external(root: Path | None) -> tuple[bool, str]:
    """Optional online confirmation of the witness publication.

    Positive contradiction (the run exists but names a different commit,
    or the API says the run does not exist) is hard failure — it is
    positive evidence of forgery. Network failure or rate limiting is
    inconclusive, never failure: offline evidence is unaffected by it.
    """
    witness, _ = _read_json(root, WITNESS_ARTIFACT)
    if witness is None or not isinstance(witness.get("publication"), dict):
        return True, "no witness publication to confirm externally"
    publication = witness["publication"]
    if publication.get("kind") != "github-actions-run":
        return True, "publication kind has no external confirmation path"
    repository = publication.get("repository", "")
    run_id = publication.get("run_id", "")
    server_url = publication.get("server_url", "")
    if repository.count("/") != 1 or not run_id.isdigit() or not server_url.startswith("https://"):
        return True, "publication is malformed; internal consistency link reports it"
    host = server_url.removeprefix("https://")
    api = "api.github.com" if host == "github.com" else f"{host}/api/v3"
    url = f"https://{api}/repos/{repository}/actions/runs/{run_id}"
    request = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            payload = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return False, f"witnessed run does not exist: {repository} run {run_id}"
        return True, f"external confirmation inconclusive (http {exc.code}); offline evidence unaffected"
    except (urllib.error.URLError, OSError, json.JSONDecodeError):
        return True, "external confirmation inconclusive (network); offline evidence unaffected"
    problems: list[str] = []
    if payload.get("head_sha") != publication.get("commit_sha"):
        problems.append("witnessed run head_sha does not match the publication commit_sha")
    run_created = _parse_rfc3339(payload.get("created_at"))
    produced_at = _parse_rfc3339(witness.get("produced_at"))
    if run_created is not None and produced_at is not None and produced_at < run_created:
        problems.append("witness produced_at predates the witnessed run creation")
    return not problems, "; ".join(problems) if problems else "witnessed run confirms the publication"


def _check_witness_tsa(root: Path | None, ca_bundle: Path | None = None) -> tuple[bool, str]:
    """RFC 3161 TSA witness verification (CLOCK_AUTHENTICITY_POLICY.md W3).

    The token binds the chain head to the named TSA's claimed time. Absence
    degrades the time-authenticity grade — never fails. A present witness
    must be internally consistent (exact schema, recomputed chain head,
    strict RFC 3339 times, token digest) AND cryptographically verify
    offline: openssl validates the TSA signature chain against the CA
    bundle and the message imprint against the chain head. genTime is the
    TSA's time claim — covered by the signature, extracted best-effort for
    the report. No fork resistance: the token is silent about other
    histories; the limit is documented, not enforced.
    """
    metadata, error = _read_json(root, TSA_METADATA_ARTIFACT)
    if metadata is None:
        return True, "absent: time-authenticity degraded to weak/declared grades only"
    problems: list[str] = []
    if set(metadata) != {"schema", "chain_head", "tsa_url", "token_file", "produced_at", "gentime", "token_sha256"}:
        problems.append("tsa witness has unexpected or missing fields")
    if metadata.get("schema") != tsa_witness.TSA_WITNESS_SCHEMA:
        problems.append(f"tsa witness schema must be {tsa_witness.TSA_WITNESS_SCHEMA}")
    chain_head = metadata.get("chain_head")
    if not _valid_digest(chain_head):
        problems.append("tsa witness chain_head is not a lowercase SHA-256 digest")
    else:
        chain_path, chain_error = _regular_file(root, "execution-log.jsonl")
        if chain_path is None:
            problems.append(chain_error or "execution log is unavailable")
        else:
            try:
                records, load_problems = check_execution_chain.load_chain(chain_path)
            except OSError:
                records, load_problems = [], ["execution log is unreadable"]
            if load_problems:
                problems.extend(load_problems)
            else:
                head, _ = check_execution_chain.verify_chain(records)
                if head != chain_head:
                    problems.append("tsa witness chain_head does not match the recomputed chain head")
    tsa_url = metadata.get("tsa_url")
    if not isinstance(tsa_url, str) or not tsa_url.startswith(("http://", "https://")):
        problems.append("tsa witness tsa_url must be an http(s) URL naming the authority")
    if metadata.get("token_file") != TSA_TOKEN_ARTIFACT:
        problems.append(f"tsa witness token_file must be {TSA_TOKEN_ARTIFACT}")
    if _parse_rfc3339(metadata.get("produced_at")) is None:
        problems.append("tsa witness produced_at does not parse as strict RFC 3339")
    gentime = metadata.get("gentime")
    if gentime is not None and _parse_rfc3339(gentime) is None:
        problems.append("tsa witness gentime is present but does not parse as strict RFC 3339")
    token_digest = metadata.get("token_sha256")
    token_path, token_error = _regular_file(root, TSA_TOKEN_ARTIFACT)
    if token_path is None:
        problems.append(token_error or "tsa token file is unavailable")
    elif not _valid_digest(token_digest):
        problems.append("tsa witness token_sha256 is not a lowercase SHA-256 digest")
    elif _sha256(token_path.read_bytes()) != token_digest:
        problems.append("tsa token digest does not match the metadata")
    elif not problems and _valid_digest(chain_head):
        bundle = ca_bundle if ca_bundle is not None else Path(tsa_witness.DEFAULT_CA_BUNDLE)
        try:
            verified, detail = tsa_witness.verify_token(chain_head, token_path, bundle)
        except (OSError, subprocess.TimeoutExpired) as exc:
            verified, detail = False, f"openssl unavailable: {type(exc).__name__}"
        if not verified:
            problems.append(f"tsa token cryptographic verification failed: {detail}")
    return not problems, "; ".join(problems) if problems else "tsa token verifies offline against the chain head"



SIGSUM_POLICY_SCHEMA = "mumei-demo.sigsum-policy/v1"


def _hex32(value: Any) -> bytes:
    if not isinstance(value, str):
        return b""
    try:
        return bytes.fromhex(value)
    except ValueError:
        return b""


def _load_sigsum_policy(policy_path: Path | None) -> tuple[dict[str, Any] | None, str | None]:
    """Load the verifier-side sigsum trust policy (schema mumei-demo.sigsum-policy/v1).

    The policy is verifier input, never producer output: it names the log
    and every trusted witness by public key AND by name — the names are
    not used for verification but make the trust decision auditable, per
    the T2-named-trust principle. Unknown fields, wrong types and an
    inconsistent quorum reject the policy fail-closed: the verifier never
    silently falls back to a weaker trust configuration. Absence of a
    policy means cryptographic verification is skipped explicitly.
    """
    if policy_path is None:
        return None, "no policy supplied"
    try:
        policy = json.loads(policy_path.read_text())
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"sigsum policy unreadable: {type(exc).__name__}"
    if not isinstance(policy, dict):
        return None, "sigsum policy must be a JSON object"
    if set(policy) != {"schema", "log", "witnesses", "quorum"}:
        return None, "sigsum policy must carry exactly schema, log, witnesses, quorum"
    if policy.get("schema") != SIGSUM_POLICY_SCHEMA:
        return None, f"sigsum policy schema must be {SIGSUM_POLICY_SCHEMA}"
    problems: list[str] = []

    log = policy.get("log")
    log_bytes = b""
    log_url = None
    if not isinstance(log, dict) or set(log) != {"name", "url", "public_key"}:
        problems.append("log must be an object with exactly name, url, public_key")
    else:
        if not isinstance(log.get("name"), str) or not log["name"]:
            problems.append("log.name must be a non-empty string naming the trusted log")
        log_url = log.get("url")
        if not isinstance(log_url, str) or not log_url.startswith(("http://", "https://")):
            problems.append("log.url must be an http(s) URL naming the trusted log")
        log_bytes = _hex32(log.get("public_key"))
        if len(log_bytes) != 32:
            problems.append("log.public_key must be 32 bytes hex")

    witnesses = policy.get("witnesses")
    witness_map: dict[bytes, bytes] = {}
    if not isinstance(witnesses, list) or not witnesses:
        problems.append("witnesses must be a non-empty list")
    else:
        for entry in witnesses:
            if not isinstance(entry, dict) or set(entry) != {"name", "public_key"}:
                problems.append("each witness must be an object with exactly name, public_key")
                witness_map = {}
                break
            if not isinstance(entry.get("name"), str) or not entry["name"]:
                problems.append("each witness name must be a non-empty string naming the trusted witness")
                witness_map = {}
                break
            raw = _hex32(entry.get("public_key"))
            if len(raw) != 32:
                problems.append("each witness public_key must be 32 bytes hex")
                witness_map = {}
                break
            witness_map[sigsum_verify.key_hash(raw)] = raw

    quorum = policy.get("quorum")
    if not isinstance(quorum, int) or isinstance(quorum, bool) or quorum < 1:
        problems.append("quorum must be a positive integer")
    elif witness_map and quorum > len(witness_map):
        problems.append("quorum must not exceed the number of trusted witnesses")
    if problems:
        return None, "; ".join(problems)
    return {
        "log_public_key": log_bytes,
        "log_url": log_url,
        "witness_keys": witness_map,
        "quorum": quorum,
    }, None


def _check_witness_sigsum(root: Path | None, policy_path: Path | None = None) -> tuple[bool, str]:
    """Sigsum transparency witness verification (witnessing sigsum upgrade).

    Unlike TSA (existence-by-time only), a complete sigsum witness gives
    fork resistance: the chain head is in a witness-cosigned append-only
    log, so a divergent hidden fork cannot satisfy the quorum policy.
    Absence degrades the grade — never fails. Structural checks always
    run; cryptographic verification runs only when the verifier supplies
    an explicit trust policy (--sigsum-policy), because the trusted key
    set is verifier input, never producer output.
    """
    metadata, error = _read_json(root, SIGSUM_METADATA_ARTIFACT)
    if metadata is None:
        return True, "absent: fork-resistance grade degraded to time-only/declared grades"
    problems: list[str] = []
    expected_keys = {"schema", "chain_head", "log_url", "log_keyhash", "submitter_keyhash",
                     "submitter_public_key", "proof_file", "collection_status", "submitted_at"}
    if set(metadata) != expected_keys:
        problems.append("sigsum witness has unexpected or missing fields")
    if metadata.get("schema") != sigsum_witness.SIGSUM_WITNESS_SCHEMA:
        problems.append(f"sigsum witness schema must be {sigsum_witness.SIGSUM_WITNESS_SCHEMA}")
    chain_head = metadata.get("chain_head")
    if not _valid_digest(chain_head):
        problems.append("sigsum witness chain_head is not a lowercase SHA-256 digest")
    else:
        chain_path, chain_error = _regular_file(root, "execution-log.jsonl")
        if chain_path is None:
            problems.append(chain_error or "execution log is unavailable")
        else:
            try:
                records, load_problems = check_execution_chain.load_chain(chain_path)
            except OSError:
                records, load_problems = [], ["execution log is unreadable"]
            if load_problems:
                problems.extend(load_problems)
            else:
                head, _ = check_execution_chain.verify_chain(records)
                if head != chain_head:
                    problems.append("sigsum witness chain_head does not match the recomputed chain head")
    log_url = metadata.get("log_url")
    if not isinstance(log_url, str) or not log_url.startswith(("http://", "https://")):
        problems.append("sigsum witness log_url must be an http(s) URL naming the log")
    if not _valid_digest(metadata.get("log_keyhash")):
        problems.append("sigsum witness log_keyhash is not a lowercase SHA-256 digest")
    if not _valid_digest(metadata.get("submitter_keyhash")):
        problems.append("sigsum witness submitter_keyhash is not a lowercase SHA-256 digest")
    submitter_key_hex = metadata.get("submitter_public_key")
    submitter_key = b""
    if not isinstance(submitter_key_hex, str):
        problems.append("sigsum witness submitter_public_key must be a hex string")
    else:
        try:
            submitter_key = bytes.fromhex(submitter_key_hex)
        except ValueError:
            submitter_key = b""
        if len(submitter_key) != 32:
            problems.append("sigsum witness submitter_public_key must be 32 bytes hex")
            submitter_key = b""
        elif _valid_digest(metadata.get("submitter_keyhash")) and sigsum_verify.key_hash(submitter_key).hex() != metadata.get("submitter_keyhash"):
            problems.append("sigsum witness submitter_public_key does not match submitter_keyhash")
    status = metadata.get("collection_status")
    if status not in ("complete", "submission-only"):
        problems.append("sigsum witness collection_status must be complete or submission-only")
    if _parse_rfc3339(metadata.get("submitted_at")) is None:
        problems.append("sigsum witness submitted_at does not parse as strict RFC 3339")
    if status == "submission-only":
        if metadata.get("proof_file") is not None:
            problems.append("submission-only witness must not carry a proof file")
        if not problems:
            return True, "submission-only: chain head reached the log but cosignatures were not collected"
        return not problems, "; ".join(problems)
    if metadata.get("proof_file") != SIGSUM_PROOF_ARTIFACT:
        problems.append(f"sigsum witness proof_file must be {SIGSUM_PROOF_ARTIFACT}")
    proof_path, proof_error = _regular_file(root, SIGSUM_PROOF_ARTIFACT)
    if proof_path is None:
        problems.append(proof_error or "sigsum proof file is unavailable")
    policy, policy_error = _load_sigsum_policy(policy_path)
    if policy is None:
        if policy_path is not None:
            # A supplied but unusable policy is a verification failure, not a
            # skip: the verifier asked for cryptographic verification under an
            # explicit trust configuration, and a degraded policy must never
            # silently weaken that ask (fail-closed).
            problems.append(f"sigsum policy supplied but unusable: {policy_error}")
        elif not problems:
            return True, f"structural checks pass; cryptographic verification skipped ({policy_error})"
    elif proof_path is not None and not problems and _valid_digest(chain_head):
        if policy.get("log_url") and isinstance(log_url, str) and log_url.rstrip("/") != policy["log_url"].rstrip("/"):
            problems.append("sigsum witness log_url does not match the verifier policy's trusted log")
        try:
            proof = sigsum_verify.parse_proof(proof_path.read_text())
            sigsum_verify.verify_proof(
                bytes.fromhex(chain_head),
                proof,
                submitter_public_key=submitter_key,
                log_public_key=policy["log_public_key"],
                witness_keys=policy["witness_keys"],
                quorum=policy["quorum"],
            )
        except sigsum_verify.SigsumVerifyError as exc:
            problems.append(f"sigsum proof cryptographic verification failed: {exc}")
    return not problems, "; ".join(problems) if problems else "sigsum proof verifies offline; fork resistance established"



def _reviewed_bench_case() -> tuple[dict[str, Any] | None, str | None]:
    cases, errors = run_contract_bench.load_cases()
    if errors:
        return None, f"reviewed contract benchmark corpus has {len(errors)} load errors"
    matches = [case for case in cases if case.get("id") == BENCH_CASE]
    if len(matches) != 1:
        return None, f"reviewed contract benchmark corpus must contain one {BENCH_CASE} case"
    case = matches[0]
    if not isinstance(case.get("ports"), dict):
        return None, f"reviewed {BENCH_CASE} case ports are unavailable"
    return case, None


def _reviewed_bench_pin() -> tuple[dict[str, Any] | None, str | None]:
    path = Path(__file__).resolve().with_name("machine_tv_stability_pins.json")
    try:
        pins = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, "reviewed machine-TV stability pins are unavailable or invalid"
    cases = pins.get("cases") if isinstance(pins, dict) else None
    pin = cases.get(BENCH_CASE) if isinstance(cases, dict) else None
    if (
        not isinstance(pin, dict)
        or set(pin) != {"buggy", "fixed"}
        or any(
            not isinstance(pin.get(variant), list)
            or len(pin[variant]) != 2
            or any(not isinstance(outcome, str) for outcome in pin[variant])
            for variant in ("buggy", "fixed")
        )
    ):
        return None, f"reviewed machine-TV stability pin for {BENCH_CASE} has an unexpected shape"
    return pin, None


def _check_bench_row(root: Path | None) -> tuple[bool, str]:
    report, report_error = _read_json(root, "bench/machine_tv_bench.json")
    case_bytes, case_error = _read_bytes(root, "bench/case.mm")
    if report is None or case_bytes is None:
        return False, "; ".join(
            error
            for value, error in ((report, report_error), (case_bytes, case_error))
            if value is None and error
        )
    if not isinstance(report, dict):
        return False, "machine-TV bench report is not an object"

    problems: list[str] = []
    if report.get("schema_version") != "mumei-demo.machine-tv-bench/v1":
        problems.append("machine-TV bench report schema_version is invalid")
    rows = report.get("cases")
    if not isinstance(rows, list):
        return False, "; ".join(problems + ["machine-TV bench cases is not a list"])
    if len(rows) != 1:
        problems.append("machine-TV bench report must contain exactly one case row")
    if len(rows) != 1 or not isinstance(rows[0], dict):
        return False, "; ".join(problems or ["machine-TV bench row is not an object"])
    row = rows[0]
    if row.get("id") != BENCH_CASE:
        problems.append(f"machine-TV bench row id does not equal {BENCH_CASE}")

    case, corpus_error = _reviewed_bench_case()
    if case is None:
        problems.append(corpus_error or "reviewed contract benchmark case is unavailable")
    else:
        for field in ("case_hash", "source_hash", "atom", "language"):
            if row.get(field) != case.get(field):
                problems.append(f"machine-TV bench row {field} does not match the reviewed corpus")
        ports = case["ports"]
        try:
            expected_source = (ports["fixed"] + run_machine_tv_bench.ENTRY).encode("utf-8")
            expected_port_hashes = {
                variant: _sha256(ports[variant].encode("utf-8"))
                for variant in ("buggy", "fixed")
            }
        except (KeyError, TypeError, AttributeError):
            problems.append("reviewed contract benchmark ports are malformed")
        else:
            if case_bytes != expected_source:
                problems.append("bench/case.mm does not equal the reviewed fixed port plus benchmark entry")
            if row.get("port_hashes") != expected_port_hashes:
                problems.append("machine-TV bench row port_hashes do not match the reviewed corpus")

    actual_pins: dict[str, list[Any]] = {}
    for variant in ("buggy", "fixed"):
        variant_row = row.get(variant)
        z3 = variant_row.get("z3") if isinstance(variant_row, dict) else None
        native = variant_row.get("native") if isinstance(variant_row, dict) else None
        actual_pins[variant] = [
            z3.get("outcome") if isinstance(z3, dict) else None,
            native.get("outcome") if isinstance(native, dict) else None,
        ]
    pin, pin_error = _reviewed_bench_pin()
    if pin is None:
        problems.append(pin_error or "reviewed machine-TV stability pin is unavailable")
    elif actual_pins != pin:
        problems.append("machine-TV bench outcomes do not match the reviewed stability pin")

    fixed = row.get("fixed")
    fixed_native = fixed.get("native") if isinstance(fixed, dict) else None
    if not isinstance(fixed_native, dict) or fixed_native.get("outcome") != "accepted":
        problems.append("fixed native benchmark outcome is not accepted")
    record_bytes, record_error = _read_bytes(root, "bench/bundle/native-bundle.json")
    if record_bytes is None:
        problems.append(record_error or "retained benchmark bundle record is unavailable")
    elif (
        not isinstance(fixed_native, dict)
        or fixed_native.get("build_id") != _sha256(record_bytes)
    ):
        problems.append("fixed native benchmark build_id does not match the retained bundle record")

    return (
        not problems,
        "; ".join(problems)
        if problems
        else "single benchmark row matches the reviewed corpus, stability pin, and retained build_id",
    )


def _check_bench_bundle(root: Path | None) -> tuple[bool, str]:
    record, error = _read_json(root, "bench/bundle/native-bundle.json")
    case_bytes, case_error = _read_bytes(root, "bench/case.mm")
    if record is None or case_bytes is None:
        return False, "; ".join(
            item
            for value, item in ((record, error), (case_bytes, case_error))
            if value is None and item
        )
    if not isinstance(record, dict):
        return False, "retained benchmark bundle record is not an object"
    problems = _record_member_problems(root, record, "bench/bundle")
    source = record.get("source")
    source_digest = source.get("source_sha256") if isinstance(source, dict) else None
    if source_digest != _sha256(case_bytes):
        problems.append("retained benchmark record source.source_sha256 does not match bench/case.mm")
    return (
        not problems,
        "; ".join(problems)
        if problems
        else "retained benchmark bundle members and source digest match their files",
    )


def _replay(root: Path | None, mumei_bin: Path) -> list[dict[str, Any]]:
    names = (
        "strict_external_certificate",
        "strict_bundle_certificate",
        "native_bundle_verify",
        "strict_audit_reference_certificate",
        "bench_accept_object",
    )
    binary = mumei_bin.resolve()
    if root is None:
        return [{"name": name, "ok": False, "detail": "evidence directory is unavailable"} for name in names]
    if not binary.is_file():
        return [{"name": name, "ok": False, "detail": "mumei binary is not a regular file"} for name in names]

    stored_result, _ = _read_json(root, "verify-result.json")
    stored_inputs = stored_result.get("inputs") if isinstance(stored_result, dict) else None
    record_bytes, record_error = _read_bytes(root, "bundle/native-bundle.json")
    evidence_bytes, evidence_error = _read_bytes(root, "evidence.json")
    with tempfile.TemporaryDirectory(prefix="chain-evidence-replay-") as temp:
        replay_root = Path(temp)
        problems: list[str] = []
        for relative in _REPLAY_FILES:
            source, error = _regular_file(root, relative)
            if source is None:
                problems.append(error or f"replay input is unavailable: {relative}")
                continue
            destination = replay_root / relative
            try:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, destination)
                destination.chmod(stat.S_IMODE(source.stat().st_mode))
            except OSError:
                problems.append(f"could not stage replay input: {relative}")
        if problems:
            detail = "; ".join(problems)
            verify_detail = detail
            if record_bytes is None:
                verify_detail = f"cannot recompute build_id for native_bundle_verify replay: {record_error}"
            elif evidence_bytes is None:
                verify_detail = (
                    "cannot recompute evidence digest for native_bundle_verify replay: "
                    f"{evidence_error}"
                )
            return [
                {"name": name, "ok": False, "detail": detail}
                for name in names[:2]
            ] + [
                {"name": "native_bundle_verify", "ok": False, "detail": verify_detail},
                {
                    "name": "strict_audit_reference_certificate",
                    "ok": False,
                    "detail": f"could not stage audit reference contract: {detail}",
                },
                {
                    "name": "bench_accept_object",
                    "ok": False,
                    "detail": f"could not stage retained benchmark inputs: {detail}",
                },
            ]

        def run(
            name: str,
            argv: list[str],
            accepted_verdict: bool = False,
            compare_inputs: bool = False,
            working_directory: Path | None = None,
        ) -> dict[str, Any]:
            try:
                result = subprocess.run(
                    [str(binary), *argv],
                    cwd=working_directory or replay_root,
                    capture_output=True,
                    text=True,
                    timeout=600,
                    check=False,
                )
            except (OSError, subprocess.TimeoutExpired) as exc:
                return {"name": name, "ok": False, "detail": f"could not complete replay: {type(exc).__name__}"}
            if accepted_verdict:
                try:
                    verdict = json.loads(result.stdout)
                except json.JSONDecodeError:
                    detail = f"exited with status {result.returncode}; replay output is not valid JSON"
                    return {"name": name, "ok": False, "detail": detail}
                if not isinstance(verdict, dict):
                    return {
                        "name": name,
                        "ok": False,
                        "detail": f"exited with status {result.returncode}; replay output is not an object",
                    }
                if result.returncode != 0 or verdict.get("verdict") != "accepted":
                    failed_layers = [
                        item.get("layer")
                        for item in verdict.get("layers", [])
                        if isinstance(item, dict) and item.get("status") == "failed"
                    ]
                    detail = f"exited with status {result.returncode}; verdict {verdict.get('verdict')!r}"
                    if failed_layers:
                        detail += f"; failed layers: {', '.join(str(layer) for layer in failed_layers)}"
                    return {"name": name, "ok": False, "detail": detail}
                if compare_inputs:
                    replay_inputs = verdict.get("inputs")
                    if not isinstance(stored_inputs, dict) or not isinstance(replay_inputs, dict):
                        return {
                            "name": name,
                            "ok": False,
                            "detail": "stored or replay verify-result.inputs is not an object",
                        }
                    keys = set(stored_inputs) | set(replay_inputs)
                    differing = sorted(
                        key
                        for key in keys
                        if key not in stored_inputs
                        or key not in replay_inputs
                        or stored_inputs[key] != replay_inputs[key]
                    )
                    if differing:
                        return {
                            "name": name,
                            "ok": False,
                            "detail": f"replay verify-result.inputs differs at: {', '.join(differing)}",
                        }
                return {"name": name, "ok": True, "detail": "native-bundle verify replay accepted"}
            if result.returncode != 0:
                return {"name": name, "ok": False, "detail": f"exited with status {result.returncode}"}
            return {"name": name, "ok": True, "detail": "command exited with status 0"}

        first = run("strict_external_certificate", ["verify-cert", "--strict", "chain.proof.json", "chain.mm"])
        second = run(
            "strict_bundle_certificate",
            ["verify-cert", "--strict", "bundle/proof-cert.json", "chain.mm"],
        )
        staged_record = replay_root / "bundle/native-bundle.json"
        staged_evidence = replay_root / "evidence.json"
        try:
            # W5a trusted-child closure: the verify-cert children above ran
            # with replay_root as their working directory, so the staged
            # inputs are child-influenced by the time the parent reads them
            # back for digest recomputation — a child can replace them with
            # symlinks/nonregulars. Zero bytes are read on contamination.
            replay_record_bytes = evidence_containment.closed_read_bytes(staged_record)
            replay_evidence_bytes = evidence_containment.closed_read_bytes(staged_evidence)
        except evidence_containment.UntrustedSourceRefused as exc:
            third = {
                "name": "native_bundle_verify",
                "ok": False,
                "detail": f"replay input is contaminated: {exc}",
            }
        except OSError as exc:
            third = {
                "name": "native_bundle_verify",
                "ok": False,
                "detail": f"cannot recompute replay input digests: {type(exc).__name__}",
            }
        else:
            replay_manifest = replay_root / "manifest.json"
            manifest_error = _write_replay_manifest(
                replay_manifest,
                canonical_verify_manifest(
                    _sha256(replay_record_bytes),
                    _sha256(replay_evidence_bytes),
                ),
            )
            if manifest_error is not None:
                third = {
                    "name": "native_bundle_verify",
                    "ok": False,
                    "detail": manifest_error,
                }
            else:
                third = run(
                    "native_bundle_verify",
                    ["native-bundle", "verify", "--json", "manifest.json"],
                    True,
                    True,
                )
        try:
            audit_report = verify_ci_evidence_pack.verify_evidence_pack(
                root / "audit-pack",
                mumei_bin=binary,
                reference_contract=replay_root / "audit-reference.mm",
            )
        except Exception as exc:
            fourth = {
                "name": "strict_audit_reference_certificate",
                "ok": False,
                "detail": str(exc) or type(exc).__name__,
            }
        else:
            performed = (
                isinstance(audit_report, dict)
                and audit_report.get("reference_proof_revalidation") == "performed"
            )
            fourth = {
                "name": "strict_audit_reference_certificate",
                "ok": performed,
                "detail": (
                    "audit reference proof certificate revalidated"
                    if performed
                    else "audit reference proof certificate revalidation was not performed"
                ),
            }
        staged_bench_record = replay_root / "bench/bundle/native-bundle.json"
        bench_case, bench_case_error = _reviewed_bench_case()
        try:
            # W5a: same trusted-child closure as the manifest-input reads —
            # children executed inside replay_root before this read.
            bench_record_bytes = evidence_containment.closed_read_bytes(staged_bench_record)
        except evidence_containment.UntrustedSourceRefused as exc:
            fifth = {
                "name": "bench_accept_object",
                "ok": False,
                "detail": f"retained benchmark record is contaminated: {exc}",
            }
        except OSError as exc:
            fifth = {
                "name": "bench_accept_object",
                "ok": False,
                "detail": f"cannot recompute retained benchmark build_id: {type(exc).__name__}",
            }
        else:
            if bench_case is None:
                fifth = {
                    "name": "bench_accept_object",
                    "ok": False,
                    "detail": bench_case_error or "reviewed benchmark case is unavailable",
                }
            else:
                bench_work = replay_root / "bench"
                try:
                    result = subprocess.run(
                        [
                            str(binary),
                            "native-bundle",
                            "accept-object",
                            "--expected-build-id",
                            _sha256(bench_record_bytes),
                            "--json",
                            "bundle",
                            "case.mm",
                        ],
                        cwd=bench_work,
                        capture_output=True,
                        text=True,
                        timeout=600,
                        check=False,
                    )
                except (OSError, subprocess.TimeoutExpired) as exc:
                    fifth = {
                        "name": "bench_accept_object",
                        "ok": False,
                        "detail": f"could not complete replay: {type(exc).__name__}",
                    }
                else:
                    outcome, reason = run_machine_tv_bench.acceptance_verdict(
                        {
                            "exit": result.returncode,
                            "stdout": result.stdout,
                            "stderr": result.stderr,
                        },
                        _sha256(bench_record_bytes),
                        bench_case["atom"],
                    )
                    fifth = {
                        "name": "bench_accept_object",
                        "ok": outcome == "accepted",
                        "detail": (
                            "retained benchmark bundle acceptance replay accepted"
                            if outcome == "accepted"
                            else f"retained benchmark bundle replay {outcome}: {reason}"
                        ),
                    }
        return [first, second, third, fourth, fifth]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="chain-evidence directory to verify")
    parser.add_argument("--mumei-bin", type=Path, help="optionally replay verification with this mumei binary")
    parser.add_argument("--json", action="store_true", help="emit machine-readable verification results")
    parser.add_argument(
        "--tsa-ca-bundle",
        type=Path,
        default=None,
        help="CA bundle for offline TSA token verification (default: host system bundle)",
    )
    parser.add_argument(
        "--sigsum-policy",
        type=Path,
        help="sigsum trust policy JSON (log key, witness keys, quorum) enabling cryptographic witness verification",
    )
    parser.add_argument(
        "--online",
        action="store_true",
        help="additionally confirm witness publications against the external service (network)",
    )
    return parser


def verify_evidence(
    directory: Path,
    *,
    online: bool = False,
    tsa_ca_bundle: Path | None = None,
    sigsum_policy: Path | None = None,
    mumei_bin: Path | None = None,
) -> dict[str, Any]:
    """Run every link check against an evidence directory and return the
    machine-readable report. Library entry point shared by the CLI and the
    trust-report prototype — one code path, so the report can never diverge
    from the verifier it classifies."""
    root, root_error = _resolve_root(directory)
    checks = (
        ("artifact_digests", _check_artifact_digests),
        ("execution_chain", _check_execution_chain),
        ("certificate_source", _check_certificate_source),
        ("bundle_source", _check_bundle_source),
        ("bundle_members", _check_bundle_members),
        ("build_id", _check_build_id),
        ("verify_inputs", _check_verify_inputs),
        ("verify_verdict", _check_verify_verdict),
        ("machine_tv", _check_machine_tv),
        ("audit_pack", _check_audit_pack),
        ("audit_reference", _check_audit_reference),
        ("audit_build_id", _check_audit_build_id),
        ("audit_candidate", _check_audit_candidate),
        ("bench_row", _check_bench_row),
        ("bench_bundle", _check_bench_bundle),
        ("time_consistency", _check_time_consistency),
        ("witness_record", _check_witness_record),
        ("witness_tsa", _check_witness_tsa),
        ("witness_sigsum", _check_witness_sigsum),
    )
    if online:
        checks = checks + (("witness_external", _check_witness_external),)
    links: list[dict[str, Any]] = []
    for name, check in checks:
        if root is None:
            ok, detail = False, root_error or "evidence directory is unavailable"
        else:
            try:
                if name == "witness_tsa":
                    ok, detail = check(root, tsa_ca_bundle)  # type: ignore[misc]
                elif name == "witness_sigsum":
                    ok, detail = check(root, sigsum_policy)  # type: ignore[misc]
                else:
                    ok, detail = check(root)
            except (OSError, TypeError, ValueError, KeyError) as exc:
                ok, detail = False, f"malformed input: {type(exc).__name__}"
        links.append({"name": name, "ok": ok, "detail": detail})

    replay = _replay(root, mumei_bin) if mumei_bin else []
    ok = all(link["ok"] for link in links) and all(item["ok"] for item in replay)
    return {
        "schema_version": CHECK_SCHEMA,
        "ok": ok,
        "links": links,
        "replay": replay,
        "links_not_established": LINKS_NOT_ESTABLISHED,
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = verify_evidence(
        args.directory,
        online=args.online,
        tsa_ca_bundle=args.tsa_ca_bundle,
        sigsum_policy=args.sigsum_policy,
        mumei_bin=args.mumei_bin,
    )
    links = report["links"]
    replay = report["replay"]
    ok = report["ok"]
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        for item in links:
            print(f"{'PASS' if item['ok'] else 'FAIL'} {item['name']}: {item['detail']}")
        for item in replay:
            print(f"{'PASS' if item['ok'] else 'FAIL'} replay {item['name']}: {item['detail']}")
        print(f"overall: {'PASS' if ok else 'FAIL'}")
        print("links not established:")
        for link in LINKS_NOT_ESTABLISHED:
            print(f"- {link}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
