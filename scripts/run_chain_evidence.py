#!/usr/bin/env python3
"""Produce one linked verification-to-native-bundle chain-evidence directory."""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import check_execution_chain  # noqa: E402
from scripts.verify_chain_evidence import (  # noqa: E402
    LINKS_NOT_ESTABLISHED,
    REQUIRED_ARTIFACTS,
    canonical_verify_manifest,
)

TIMEOUT_SECONDS = 600


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, value: dict[str, Any]) -> None:
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def _read_json(path: Path, label: str) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"{label} did not produce valid JSON") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"{label} did not produce a JSON object")
    return value


def _run_stage(
    mumei_bin: Path,
    output: Path,
    stage: str,
    arguments: list[str],
    stdout_path: Path | None = None,
) -> str:
    try:
        result = subprocess.run(
            [str(mumei_bin), *arguments],
            cwd=output,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"stage '{stage}' timed out after {TIMEOUT_SECONDS} seconds") from exc
    except OSError as exc:
        raise RuntimeError(f"stage '{stage}' could not start ({type(exc).__name__})") from exc
    if result.returncode != 0:
        raise RuntimeError(f"stage '{stage}' exited with status {result.returncode}")
    if stdout_path is not None:
        stdout_path.write_text(result.stdout, encoding="utf-8")
    return result.stdout


def _prepare_output(path: Path) -> Path:
    if path.is_symlink():
        raise RuntimeError("output directory must not be a symlink")
    if path.exists():
        if not path.is_dir():
            raise RuntimeError("output path exists and is not a directory")
        if any(path.iterdir()):
            raise RuntimeError("output directory must not exist or must be empty")
    else:
        try:
            path.mkdir(parents=True)
        except OSError as exc:
            raise RuntimeError("stage 'prepare-output' could not create the output directory") from exc
    return path.resolve()


def produce(mumei_bin: Path, source: Path, output: Path) -> Path:
    binary = mumei_bin.expanduser().resolve()
    if not binary.is_file():
        raise RuntimeError("mumei binary is not a regular file")
    source_path = source.expanduser().resolve()
    if not source_path.is_file():
        raise RuntimeError("source file is not a regular file")
    output_path = _prepare_output(output.expanduser().absolute())

    try:
        shutil.copyfile(source_path, output_path / "chain.mm")
    except OSError as exc:
        raise RuntimeError("stage 'copy-source' could not copy the source file") from exc
    version = _run_stage(binary, output_path, "version", ["--version"]).strip()
    if not version:
        raise RuntimeError("stage 'version' produced empty output")

    _run_stage(binary, output_path, "verify", ["verify", "chain.mm", "--json", "--proof-cert"], output_path / "verify.json")
    log_source = output_path / ".mumei" / "execution-log.jsonl"
    if not log_source.is_file():
        raise RuntimeError("stage 'copy-execution-log' could not find .mumei/execution-log.jsonl")
    try:
        shutil.copyfile(log_source, output_path / "execution-log.jsonl")
    except OSError as exc:
        raise RuntimeError("stage 'copy-execution-log' could not copy the execution log") from exc

    _run_stage(binary, output_path, "native-bundle build", ["native-bundle", "build", "chain.mm", "-o", "bundle"])
    record_path = output_path / "bundle" / "native-bundle.json"
    build_id = _sha256(record_path)
    _run_stage(
        binary,
        output_path,
        "native-bundle recheck-llvm",
        [
            "native-bundle",
            "recheck-llvm",
            "--expected-build-id",
            build_id,
            "--json",
            "bundle",
            "chain.mm",
        ],
        output_path / "evidence.json",
    )

    evidence_digest = _sha256(output_path / "evidence.json")
    manifest_path = output_path / "manifest.json"
    try:
        manifest_path.write_bytes(canonical_verify_manifest(build_id, evidence_digest))
    except OSError as exc:
        raise RuntimeError("stage 'write-manifest' could not create the verify manifest") from exc
    _run_stage(
        binary,
        output_path,
        "native-bundle verify",
        ["native-bundle", "verify", "--json", "manifest.json"],
        output_path / "verify-result.json",
    )
    try:
        manifest_path.unlink()
    except OSError as exc:
        raise RuntimeError("stage 'remove-verify-manifest' could not remove the temporary manifest") from exc
    _run_stage(
        binary,
        output_path,
        "native-bundle accept-object",
        ["native-bundle", "accept-object", "--expected-build-id", build_id, "--json", "bundle", "chain.mm"],
        output_path / "machine-tv.json",
    )

    external_certificate = _read_json(output_path / "chain.proof.json", "verify")
    bundle_certificate = _read_json(output_path / "bundle" / "proof-cert.json", "native-bundle build")
    log_records, load_problems = check_execution_chain.load_chain(output_path / "execution-log.jsonl")
    head, fold_problems = check_execution_chain.verify_chain(log_records)
    if load_problems or fold_problems or not log_records or head is None:
        raise RuntimeError("stage 'execution-chain' produced an invalid or empty execution log")
    artifacts = {relative: _sha256(output_path / relative) for relative in REQUIRED_ARTIFACTS}
    chain_evidence = {
        "schema_version": "mumei-demo.chain-evidence/v2",
        "producer": {"verifier": version},
        "artifacts": artifacts,
        "claims": {
            "source_sha256": _sha256(output_path / "chain.mm"),
            "certificate_hash": external_certificate.get("certificate_hash"),
            "bundle_certificate_hash": bundle_certificate.get("certificate_hash"),
            "build_id": build_id,
            "chain_head": log_records[-1].get("chain_digest"),
        },
        "links_not_established": LINKS_NOT_ESTABLISHED,
    }
    _write_json(output_path / "chain-evidence.json", chain_evidence)
    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", required=True, type=Path, help="path to the mumei executable")
    parser.add_argument("--source", type=Path, default=Path("chain-evidence/chain.mm"))
    parser.add_argument("--output", type=Path, default=Path("reports/chain-evidence"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = produce(args.mumei_bin, args.source, args.output)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"chain evidence written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
