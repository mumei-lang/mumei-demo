#!/usr/bin/env python3
"""Produce one linked verification-to-native-bundle chain-evidence directory."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import build_ci_evidence_pack, check_execution_chain, sigsum_witness, tsa_witness  # noqa: E402
from scripts import evidence_containment as ec  # noqa: E402
from scripts.verify_chain_evidence import (  # noqa: E402
    BENCH_CASE,
    LINKS_NOT_ESTABLISHED,
    REQUIRED_ARTIFACTS,
    canonical_verify_manifest,
)

TIMEOUT_SECONDS = 600


def _sha256(path: Path) -> str:
    # W5a trusted-child handoff closure: every file hashed here is either
    # child-created scratch output or a copy derived from it, so the read
    # passes no-follow/no-nonregular closure first — a pre-planted symlink
    # or FIFO victim is refused with zero bytes read rather than hashed.
    return hashlib.sha256(ec.closed_read_bytes(path)).hexdigest()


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
        # W5a: the capture path lives in the child's working directory, so a
        # child can pre-create it as a symlink/nonregular before exiting.
        # Exclusive no-follow creation refuses anything pre-planted — the
        # parent never writes through a child-controlled redirection.
        try:
            ec.atomic_write_bytes(stdout_path, result.stdout.encode("utf-8"))
        except (ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
            raise RuntimeError(f"stage '{stage}' capture path is contaminated: {exc}") from exc
        except OSError as exc:
            raise RuntimeError(f"stage '{stage}' could not write captured output ({type(exc).__name__})") from exc
    return result.stdout


def _run_bench_stage(
    repository: Path,
    mumei_bin: Path,
    report_path: Path,
    retained_root: Path,
) -> float:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    arguments = [
        sys.executable,
        "scripts/run_machine_tv_bench.py",
        "--mumei-bin",
        str(mumei_bin),
        "--only",
        BENCH_CASE,
        "--jobs",
        "1",
        "--output",
        str(report_path),
        "--retain-bundles",
        str(retained_root),
    ]
    started = time.monotonic()
    try:
        result = subprocess.run(
            arguments,
            cwd=repository,
            capture_output=True,
            text=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"stage 'bench' timed out after {TIMEOUT_SECONDS} seconds") from exc
    except OSError as exc:
        raise RuntimeError(f"stage 'bench' could not start ({type(exc).__name__})") from exc
    if result.returncode != 0:
        raise RuntimeError(f"stage 'bench' exited with status {result.returncode}")
    elapsed = time.monotonic() - started
    print(f"stage 'bench' completed in {elapsed:.3f} seconds", file=sys.stderr)
    return elapsed


def _prepare_output(path: Path) -> Path:
    """Closure and one-issuance invariant for the persistent output root.

    The binding is purely lexical — the caller lexicalizes with
    ``os.path.abspath`` and this function never calls ``.resolve()``, which
    would silently erase symlink identity of the target and its
    parent components. A symlinked target, any symlinked or non-directory
    parent component, or an existing non-directory target is refused before
    any persistent byte is written. The absent-or-empty invariant is
    unchanged: the chain-evidence tree is immutable one-issuance evidence,
    never silently superseded. The directory itself is intentionally not
    created here — the complete tree is built in a fresh unpredictable
    sibling staging directory and published atomically by rename only after
    every byte, witness and the final summary are written, so a failure
    never leaves partial evidence at the final path.
    """
    problem = ec.output_root_problem(path)
    if problem is not None:
        raise RuntimeError(f"stage 'prepare-output' refused the output root: {problem}")
    if path.exists() and any(path.iterdir()):
        raise RuntimeError("output directory must not exist or must be empty")
    return path


def produce(
    mumei_bin: Path,
    source: Path,
    output: Path,
    mumei_agent_repo: Path,
    mumei_agent_python: Path,
) -> Path:
    binary = mumei_bin.expanduser().resolve()
    if not binary.is_file():
        raise RuntimeError("mumei binary is not a regular file")
    source_path = source.expanduser().resolve()
    if not source_path.is_file():
        raise RuntimeError("source file is not a regular file")
    agent_repo = mumei_agent_repo.expanduser().resolve()
    agent_python = mumei_agent_python.expanduser().absolute()
    output_path = _prepare_output(Path(os.path.abspath(output.expanduser())))

    scenario_dir = Path(__file__).resolve().parents[1] / "scenarios" / "ci_evidence_pack"
    reference_contract = scenario_dir / "reference" / "safe_divide.mm"

    with tempfile.TemporaryDirectory(prefix="chain-evidence-work-") as temporary_work:
        work_path = Path(temporary_work)
        try:
            shutil.copyfile(source_path, work_path / "chain.mm")
        except OSError as exc:
            raise RuntimeError("stage 'copy-source' could not copy the source file") from exc
        version = _run_stage(binary, work_path, "version", ["--version"]).strip()
        if not version:
            raise RuntimeError("stage 'version' produced empty output")

        _run_stage(
            binary,
            work_path,
            "verify",
            ["verify", "chain.mm", "--json", "--proof-cert"],
            work_path / "verify.json",
        )
        log_source = work_path / ".mumei" / "execution-log.jsonl"
        # honesty nit: is_file() follows symlinks, so a dangling symlink would
        # be misclassified as ordinary absence — distinguish contamination
        # (anything exists but is not a regular file) from true absence.
        if not log_source.is_file():
            if os.path.lexists(log_source):
                raise RuntimeError(
                    "stage 'copy-execution-log' found .mumei/execution-log.jsonl but it is not a regular file — contamination, not absence"
                )
            raise RuntimeError("stage 'copy-execution-log' could not find .mumei/execution-log.jsonl")
        try:
            ec.copy_file_closed(log_source, work_path / "execution-log.jsonl")
        except ec.UntrustedSourceRefused as exc:
            raise RuntimeError(f"stage 'copy-execution-log' refused a contaminated execution log: {exc}") from exc
        except (OSError, ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
            raise RuntimeError("stage 'copy-execution-log' could not copy the execution log") from exc

        _run_stage(
            binary,
            work_path,
            "native-bundle build",
            ["native-bundle", "build", "chain.mm", "-o", "bundle"],
        )
        try:
            build_id = _sha256(work_path / "bundle" / "native-bundle.json")
        except ec.UntrustedSourceRefused as exc:
            raise RuntimeError(f"stage 'native-bundle build' produced a contaminated bundle record: {exc}") from exc
        _run_stage(
            binary,
            work_path,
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
            work_path / "evidence.json",
        )

        evidence_digest = _sha256(work_path / "evidence.json")
        manifest_path = work_path / "manifest.json"
        try:
            ec.atomic_write_bytes(manifest_path, canonical_verify_manifest(build_id, evidence_digest))
        except (ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
            raise RuntimeError(f"stage 'write-manifest' manifest path is contaminated: {exc}") from exc
        except OSError as exc:
            raise RuntimeError("stage 'write-manifest' could not create the verify manifest") from exc
        _run_stage(
            binary,
            work_path,
            "native-bundle verify",
            ["native-bundle", "verify", "--json", "manifest.json"],
            work_path / "verify-result.json",
        )
        try:
            manifest_path.unlink()
        except OSError as exc:
            raise RuntimeError("stage 'remove-verify-manifest' could not remove the temporary manifest") from exc
        _run_stage(
            binary,
            work_path,
            "native-bundle accept-object",
            ["native-bundle", "accept-object", "--expected-build-id", build_id, "--json", "bundle", "chain.mm"],
            work_path / "machine-tv.json",
        )

        try:
            with tempfile.TemporaryDirectory(prefix="chain-evidence-audit-pack-") as temporary_dir:
                temporary_output = Path(temporary_dir)
                build_ci_evidence_pack.build_evidence_pack(
                    scenario_dir=scenario_dir,
                    output_dir=temporary_output,
                    agent_repo=agent_repo,
                    agent_python=agent_python,
                    mumei_bin=binary,
                    native_bundle_record=work_path / "bundle" / "native-bundle.json",
                )
                # W5a: the evidence-pack tree is child/agent-produced output
                # crossing back into the parent — scan the whole tree
                # no-follow before any byte is copied.
                ec.copy_tree_closed(
                    temporary_output / "evidence-pack",
                    work_path / "audit-pack",
                )
                # W5a: although the source is a static repo contract, the
                # destination lives in the child-working scratch root and
                # earlier child stages (verify/native-bundle build/...) ran
                # before this copy — a child can pre-create
                # audit-reference.mm as a symlink/FIFO. Exclusive no-follow
                # create refuses anything pre-planted; the copied bytes are
                # identical to the pre-migration copyfile.
                ec.copy_file_closed(reference_contract, work_path / "audit-reference.mm")
        except build_ci_evidence_pack.EvidencePackError as exc:
            raise RuntimeError(f"stage 'audit-pack' failed ({exc})") from exc
        except ec.UntrustedSourceRefused as exc:
            raise RuntimeError(f"stage 'audit-pack' refused a contaminated evidence-pack tree: {exc}") from exc
        except (OSError, ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
            raise RuntimeError(f"stage 'audit-pack' failed ({type(exc).__name__})") from exc

        repository = Path(__file__).resolve().parents[1]
        retained_root = work_path / "bench-retained"
        _run_bench_stage(
            repository,
            binary,
            work_path / "bench" / "machine_tv_bench.json",
            retained_root,
        )
        retained_fixed = retained_root / BENCH_CASE / "fixed"
        try:
            # W5a: retained benchmark artifacts are bench-child-created
            # output — every copy crosses the child→parent handoff closed.
            ec.copy_file_closed(retained_fixed / "case.mm", work_path / "bench" / "case.mm")
            for name in (
                "native-bundle.json",
                "proof-cert.json",
                "program.ll",
                "program.o",
                "program",
            ):
                destination = work_path / "bench" / "bundle" / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                ec.copy_file_closed(retained_fixed / "bundle" / name, destination)
        except ec.UntrustedSourceRefused as exc:
            raise RuntimeError(f"stage 'bench' refused a contaminated retained bundle member: {exc}") from exc
        except (OSError, ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
            raise RuntimeError(f"stage 'bench' could not retain fixed bundle ({type(exc).__name__})") from exc

        # W4c packaging tail containment: the persistent output tree is an
        # immutable one-issuance evidence tree. Every persistent byte — the
        # copied artifacts, the witness artifacts and the final
        # chain-evidence.json summary — is written into a fresh unpredictable
        # sibling staging directory first, so no pre-planted contamination can
        # exist at any write target, and published by a single atomic rename
        # only after the complete tree is finished. A failure anywhere in the
        # tail removes the staging tree and leaves nothing at the final path:
        # no partial evidence is ever published. An active same-directory
        # racing attacker is out of scope; pre-planted contamination is closed.
        staging = ec.make_staging_dir(output_path)
        published = False
        try:
            try:
                # W5a: several work_tree members are child-created output
                # (chain.proof.json, bundle/*, bench/*) — every copy into the
                # persistent staging tree crosses the handoff closed. The
                # copies are byte-identical to the pre-migration copyfile.
                for relative in REQUIRED_ARTIFACTS:
                    if relative.startswith("audit-pack/"):
                        continue
                    destination = staging / relative
                    destination.parent.mkdir(parents=True, exist_ok=True)
                    ec.copy_file_closed(work_path / relative, destination)
                ec.copy_tree_closed(
                    work_path / "audit-pack",
                    staging / "audit-pack",
                )
            except ec.UntrustedSourceRefused as exc:
                raise RuntimeError(f"stage 'copy-artifacts' refused contaminated child output: {exc}") from exc
            except (OSError, ec.OverwriteConflict, ec.SymlinkTargetRefused) as exc:
                raise RuntimeError(f"stage 'copy-artifacts' failed ({type(exc).__name__})") from exc

            external_certificate = _read_json(staging / "chain.proof.json", "verify")
            bundle_certificate = _read_json(staging / "bundle" / "proof-cert.json", "native-bundle build")
            log_records, load_problems = check_execution_chain.load_chain(staging / "execution-log.jsonl")
            head, fold_problems = check_execution_chain.verify_chain(log_records)
            if load_problems or fold_problems or not log_records or head is None:
                raise RuntimeError("stage 'execution-chain' produced an invalid or empty execution log")
            build_id = _sha256(staging / "bundle" / "native-bundle.json")
            chain_head = log_records[-1].get("chain_digest")
            # W2 weak external witness: inside a GitHub Actions run, bind the
            # chain head to the run identity. The binding is externally
            # confirmable because GitHub records runs server-side; its honest
            # limits (retention, force-push, deletion) are documented in
            # docs/CLOCK_AUTHENTICITY_POLICY.md. Outside CI no witness is
            # produced and the time-authenticity grade degrades — never fails.
            if os.environ.get("GITHUB_RUN_ID") and os.environ.get("GITHUB_REPOSITORY"):
                witness = {
                    "schema": "mumei-demo.chain-witness/v1",
                    "chain_head": chain_head,
                    "produced_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "publication": {
                        "kind": "github-actions-run",
                        "repository": os.environ["GITHUB_REPOSITORY"],
                        "run_id": os.environ["GITHUB_RUN_ID"],
                        "run_attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
                        "commit_sha": os.environ.get("GITHUB_SHA", ""),
                        "workflow": os.environ.get("GITHUB_WORKFLOW", ""),
                        "server_url": os.environ.get("GITHUB_SERVER_URL", "https://github.com"),
                    },
                }
                _write_json(staging / "witness.json", witness)
            # W3 strong external witness: best-effort RFC 3161 TSA token
            # binding the chain head to the authority's claimed time.
            # Acquisition is online, verification offline; failure to acquire
            # degrades the grade exactly like an absent CI witness — never
            # fails.
            tsa_witness.attempt_witness(chain_head, staging)
            # sigsum transparency witness: same best-effort discipline —
            # failure or absent configuration degrades the fork-resistance
            # grade only.
            sigsum_witness.attempt_witness(chain_head, staging)
            artifacts = {relative: _sha256(staging / relative) for relative in REQUIRED_ARTIFACTS}
            if (staging / "witness.json").is_file():
                artifacts["witness.json"] = _sha256(staging / "witness.json")
            if (staging / tsa_witness.TSA_METADATA_FILE).is_file():
                artifacts[tsa_witness.TSA_METADATA_FILE] = _sha256(staging / tsa_witness.TSA_METADATA_FILE)
                artifacts[tsa_witness.TSA_TOKEN_FILE] = _sha256(staging / tsa_witness.TSA_TOKEN_FILE)
            if (staging / sigsum_witness.SIGSUM_METADATA_FILE).is_file():
                artifacts[sigsum_witness.SIGSUM_METADATA_FILE] = _sha256(staging / sigsum_witness.SIGSUM_METADATA_FILE)
                if (staging / sigsum_witness.SIGSUM_PROOF_FILE).is_file():
                    artifacts[sigsum_witness.SIGSUM_PROOF_FILE] = _sha256(staging / sigsum_witness.SIGSUM_PROOF_FILE)
            chain_evidence = {
                "schema_version": "mumei-demo.chain-evidence/v4",
                "producer": {"verifier": version},
                "artifacts": artifacts,
                "claims": {
                    "source_sha256": _sha256(staging / "chain.mm"),
                    "certificate_hash": external_certificate.get("certificate_hash"),
                    "bundle_certificate_hash": bundle_certificate.get("certificate_hash"),
                    "build_id": build_id,
                    "chain_head": chain_head,
                },
                "links_not_established": LINKS_NOT_ESTABLISHED,
            }
            _write_json(staging / "chain-evidence.json", chain_evidence)
            ec.publish_staged_tree(staging, output_path)
            published = True
        finally:
            if not published:
                shutil.rmtree(staging, ignore_errors=True)
    return output_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", required=True, type=Path, help="path to the mumei executable")
    parser.add_argument("--mumei-agent-repo", required=True, type=Path)
    parser.add_argument("--mumei-agent-python", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=Path("chain-evidence/chain.mm"))
    parser.add_argument("--output", type=Path, default=Path("reports/chain-evidence"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        output = produce(
            args.mumei_bin,
            args.source,
            args.output,
            args.mumei_agent_repo,
            args.mumei_agent_python,
        )
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"chain evidence written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
