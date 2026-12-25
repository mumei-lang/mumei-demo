#!/usr/bin/env python3
"""Run mumei-agent's composite consumer gate over a valid chain and broken ones.

The package is produced by mumei-agent's two-stage cvc5 pilot wrapper with a
real Core binary. The solver is a replay of a recorded cvc5 1.5.0 proof. Unless
--ethos-bin and --cpc-signature-root are given, the proof checker is a stand-in
that accepts only the recorded proof bytes, so it checks no proof. The consumer's
validator and adapter pins come from the mumei-agent checkout, never from the
produced package.

Nothing here adopts an external verifier or grants proof authority.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demos" / "external_verifier_composite"
RECORDED = DEMO / "recorded"
PROOF = RECORDED / "cvc5-1.5.0-proof.cpc"
MATRIX = DEMO / "matrix.json"
BUNDLE_MEMBERS = (
    "correspondence-manifest.json",
    "semantic-contract.json",
    "solver-input.smt2",
    "source.mm",
)
PROOF_WITNESS = "cvc5.cpc-proof/v1"
REPORT_WITNESS = "mumei.semantic-correspondence-report/v1"
REPLAY_VERSION = "1.5.0-recorded-replay"


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_json(path: Path):
    return json.loads(path.read_bytes())


def write_json(path: Path, document) -> bytes:
    data = json.dumps(document).encode("utf-8")
    path.write_bytes(data)
    return data


def executable(path: Path, body: str) -> Path:
    path.write_text(f"#!/usr/bin/python3\n{body}", encoding="utf-8")
    path.chmod(0o700)
    return path


class Lab:
    """One produced package plus the consumer's own policies and tools."""

    def __init__(self, root: Path, args: argparse.Namespace):
        self.root = root
        self.agent = args.mumei_agent_repo
        self.python = args.mumei_agent_python
        self.core = args.mumei_bin
        self.stand_in_checker = args.ethos_bin is None
        bundle = root / "bundle"
        bundle.mkdir()
        for name in BUNDLE_MEMBERS:
            shutil.copyfile(RECORDED / name, bundle / name)
        self.requirement = self._requirement(bundle)
        self.package = root / "package"
        process = self._agent_python(
            str(self.agent / "tests" / "fixtures" / "cvc5cpc_two_stage.py"),
            "--bundle",
            str(bundle),
            "--cvc5",
            str(self._replay_solver()),
            "--core",
            str(self.core),
            "--requirement",
            str(self.requirement),
            "--output",
            str(self.package),
        )
        if process.returncode != 0:
            raise RuntimeError(f"two-stage producer failed: {process.stderr.strip()}")
        if self.stand_in_checker:
            self.checker, self.signature = self._stand_in_checker()
        else:
            self.checker, self.signature = args.ethos_bin, args.cpc_signature_root
        self.artifact_policy = self._artifact_policy()
        self.policy = self._composite_policy()

    def _agent_python(self, *argv: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [str(self.python), *argv],
            cwd=self.agent,
            capture_output=True,
            text=True,
            env={"PYTHONPATH": str(self.agent), "PATH": "/usr/bin:/bin"},
            timeout=180,
        )

    def _requirement(self, bundle: Path) -> Path:
        contract = load_json(bundle / "semantic-contract.json")
        path = self.root / "requirement.json"
        write_json(
            path,
            {
                "schema_version": "mumei.evidence-requirement/v1",
                "subject_sha256": sha((bundle / "source.mm").read_bytes()),
                "obligation_id": contract["obligation_id"],
                "semantics": {
                    "profile": contract["profile"],
                    "integer_model": "wrapping_i64",
                    "target_triple": None,
                },
                "minimum_assurance": "unbounded_proof",
                "correspondence_status": ["validated"],
                "excluded_assumptions": [],
            },
        )
        return path

    def _replay_solver(self) -> Path:
        return executable(
            self.root / "replay-cvc5",
            "import sys\n"
            "if sys.argv[1:] == ['--version']:\n"
            f"    print('cvc5 {REPLAY_VERSION}')\n"
            "    sys.exit(0)\n"
            "sys.stdin.buffer.read()\n"
            f"sys.stdout.buffer.write(bytes.fromhex('{PROOF.read_bytes().hex()}'))\n",
        )

    def _stand_in_checker(self) -> tuple[Path, Path]:
        recorded = sha(recorded_proof_body())
        checker = executable(
            self.root / "stand-in-checker",
            "import hashlib, sys\n"
            "with open(sys.argv[-1], 'rb') as proof:\n"
            "    digest = hashlib.sha256(proof.read()).hexdigest()\n"
            f"print('correct' if digest == '{recorded}' else 'incorrect')\n",
        )
        signature = self.root / "signature"
        signature.mkdir()
        (signature / "Cpc.eo").write_text("; stand-in signature\n", encoding="utf-8")
        return checker, signature

    def _artifact_policy(self) -> Path:
        process = self._agent_python(
            "-c",
            "import sys; from agent import external_artifact_recheck as r; "
            "print(r.signature_manifest_digest(sys.argv[1]))",
            str(self.signature),
        )
        if process.returncode != 0:
            raise RuntimeError("signature manifest digest failed")
        path = self.root / "artifact-policy.json"
        write_json(
            path,
            {
                "schema_version": "mumei.external-artifact-consumer-policy/v2",
                "witness_type": PROOF_WITNESS,
                "input_extraction": {"kind": "solver-input-capture-member/v1"},
                "max_artifact_bytes": 16 * 1024 * 1024,
                "checker": {
                    "kind": "ethos-cpc-reference/v1",
                    "executable_sha256": sha(self.checker.read_bytes()),
                    "signature_manifest_sha256": process.stdout.strip(),
                    "timeout_ms": 30_000,
                    "memory_mb": 256,
                },
            },
        )
        return path

    def _consumer_pins(self) -> dict:
        process = self._agent_python(
            "-c",
            "import json; from agent import semantic_correspondence_recheck as v; "
            "from tests.fixtures import cvc5cpc_adapter as a; "
            "print(json.dumps([v.VALIDATOR_ID, v.VALIDATOR_VERSION, v.__file__, "
            "a.ADAPTER_ID, a.ADAPTER_VERSION]))",
        )
        if process.returncode != 0:
            raise RuntimeError(f"consumer pins failed: {process.stderr.strip()}")
        validator, version, source, adapter, adapter_version = json.loads(
            process.stdout
        )
        return {
            "validator": {
                "id": validator,
                "version": version,
                "implementation_sha256": sha(Path(source).read_bytes()),
            },
            "adapter": {
                "id": adapter,
                "version": adapter_version,
                "protocol_version": "1",
            },
        }

    def _composite_policy(self) -> Path:
        path = self.root / "composite-policy.json"
        write_json(
            path,
            {
                "schema_version": "mumei.semantic-correspondence-composite-policy/v1",
                "source_profile": "mumei.pure-i64-comparison-bitvector/v1",
                "validation_method": "independent-structural-reencoding/v1",
                "validation_report_schema": REPORT_WITNESS,
                "edge_correspondence": "validated_by_independent_structural_reencoding",
                **self._consumer_pins(),
                "witness_types": {
                    "proof_artifact": PROOF_WITNESS,
                    "correspondence_report": REPORT_WITNESS,
                },
                "tool": {"name": "cvc5", "version": REPLAY_VERSION},
            },
        )
        return path

    def gate(
        self,
        package: Path,
        policy: Path,
        requirement: Path,
        artifact_policy: Path | None = None,
    ) -> dict:
        process = self._agent_python(
            "-m",
            "agent",
            "external-evidence-composite-gate",
            "--package",
            str(package),
            "--policy",
            str(policy),
            "--artifact-policy",
            str(artifact_policy or self.artifact_policy),
            "--requirement",
            str(requirement),
            "--core",
            str(self.core),
            "--checker",
            str(self.checker),
            "--checker-signature-root",
            str(self.signature),
        )
        if not process.stdout:
            raise RuntimeError(f"composite gate failed: {process.stderr.strip()}")
        report = json.loads(process.stdout)
        if (process.returncode == 0) != (report["outcome"] == "established"):
            raise RuntimeError("composite gate exit status contradicts its report")
        return report


def recorded_proof_body() -> bytes:
    """What the recheck hands the checker: the artifact inside `unsat ( ... )`."""
    artifact = PROOF.read_bytes()
    return artifact[len(b"unsat\n(\n") : artifact.rindex(b")")]


# Mutations. Each rebinds whatever a producer could rebind, so that a case fails
# on the property it names rather than on a stale digest.


def rewrite_capture(package: Path, name: str, key: str, data: bytes) -> None:
    capture = package / "capture"
    (capture / name).write_bytes(data)
    manifest = load_json(capture / "capture-manifest.json")
    manifest[key].update(sha256=sha(data), size_bytes=len(data))
    write_json(capture / "capture-manifest.json", manifest)


def rewrite_evidence(package: Path, change) -> None:
    evidence = load_json(package / "capture" / "evidence.json")
    change(evidence)
    data = json.dumps(evidence).encode("utf-8")
    rewrite_capture(package, "evidence.json", "stdout", data)
    acceptance = package / "acceptance"
    (acceptance / "evidence.json").write_bytes(data)
    record = load_json(acceptance / "acceptance.json")
    record["evidence_fingerprint"] = sha(data)
    write_json(acceptance / "acceptance.json", record)


def set_witness(package: Path, witness_type: str, digest: str) -> None:
    def change(evidence):
        matches = [
            witness
            for witness in evidence["external_witnesses"]
            if witness["witness_type"] == witness_type
        ]
        if len(matches) != 1:
            raise RuntimeError("mutation target is absent")
        matches[0]["statement_digest"] = digest

    rewrite_evidence(package, change)


def replace_once(data: bytes, old: bytes, new: bytes) -> bytes:
    if old not in data:
        raise RuntimeError("mutation target is absent")
    return data.replace(old, new, 1)


def weaken_bundle(package: Path) -> bytes:
    bundle = package / "correspondence"
    problem = replace_once(
        (bundle / "solver-input.smt2").read_bytes(), b"bvslt", b"bvult"
    )
    (bundle / "solver-input.smt2").write_bytes(problem)
    manifest = load_json(bundle / "correspondence-manifest.json")
    manifest["solver_input"] = {"sha256": sha(problem), "size_bytes": len(problem)}
    write_json(bundle / "correspondence-manifest.json", manifest)
    return problem


def mutated_source(package, lab):
    path = package / "correspondence" / "source.mm"
    path.write_bytes(replace_once(path.read_bytes(), b"{ 0 }", b"{ 1 }"))


def weakened_solver_input(package, lab):
    weaken_bundle(package)


def weakened_input_used_consistently(package, lab):
    problem = weaken_bundle(package)
    rewrite_capture(package, "solver-input.smt2", "solver_input", problem)
    report = load_json(package / "validation-report.json")
    digest = sha(problem)
    report.update(solver_input_sha256=digest)
    data = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
    (package / "validation-report.json").write_bytes(data)
    set_witness(package, REPORT_WITNESS, sha(data))


def tampered_proof_artifact(package, lab):
    artifact = replace_once(
        (package / "capture" / "artifact.bin").read_bytes(), b" false ", b" true "
    )
    rewrite_capture(package, "artifact.bin", "artifact", artifact)
    set_witness(package, PROOF_WITNESS, sha(artifact))


def proof_witness_digest_mismatch(package, lab):
    set_witness(package, PROOF_WITNESS, "0" * 64)


def report_witness_digest_mismatch(package, lab):
    set_witness(package, REPORT_WITNESS, "0" * 64)


def report_witness_missing(package, lab):
    def change(evidence):
        evidence["external_witnesses"] = [
            item
            for item in evidence["external_witnesses"]
            if item["witness_type"] != REPORT_WITNESS
        ]

    rewrite_evidence(package, change)


def forged_validation_report(package, lab):
    path = package / "validation-report.json"
    path.write_bytes(path.read_bytes() + b"\n")


def downgraded_correspondence_status(package, lab):
    rewrite_evidence(
        package, lambda e: e["correspondence"].update(status="assumed")
    )


def self_report_without_validation_report(package, lab):
    (package / "validation-report.json").unlink()


def missing_proof_artifact(package, lab):
    (package / "capture" / "artifact.bin").unlink()


def extra_package_member(package, lab):
    (package / "extra").write_bytes(b"")


def requirement_also_allows_assumed(package, lab):
    requirement = load_json(lab.requirement)
    requirement["correspondence_status"] = ["validated", "assumed"]
    path = package.parent / "requirement.json"
    write_json(path, requirement)
    return {"requirement": path}


def core_rejects_other_subject(package, lab):
    requirement = load_json(lab.requirement)
    requirement["subject_sha256"] = "0" * 64
    path = package.parent / "requirement.json"
    write_json(path, requirement)
    return {"requirement": path}


def unpinned_validator(package, lab):
    policy = load_json(lab.policy)
    policy["validator"]["implementation_sha256"] = "0" * 64
    path = package.parent / "policy.json"
    write_json(path, policy)
    return {"policy": path}


def incomplete_artifact_capture(package, lab):
    path = package / "capture" / "capture-manifest.json"
    manifest = load_json(path)
    manifest["artifact"]["complete"] = False
    write_json(path, manifest)


def truncated_proof_artifact(package, lab):
    artifact = (package / "capture" / "artifact.bin").read_bytes()
    truncated = artifact[: artifact.rindex(b")")]
    rewrite_capture(package, "artifact.bin", "artifact", truncated)
    set_witness(package, PROOF_WITNESS, sha(truncated))


def empty_proof_artifact(package, lab):
    rewrite_capture(package, "artifact.bin", "artifact", b"")
    set_witness(package, PROOF_WITNESS, sha(b""))


def conflicting_evidence_result(package, lab):
    rewrite_evidence(package, lambda e: e.update(result="unknown"))


def conflicting_acceptance_record(package, lab):
    path = package / "acceptance" / "acceptance.json"
    record = load_json(path)
    record["verdict"] = "rejected"
    write_json(path, record)


def conflicting_acceptance_evidence(package, lab):
    evidence_path = package / "acceptance" / "evidence.json"
    data = evidence_path.read_bytes() + b"\n"
    evidence_path.write_bytes(data)
    record_path = package / "acceptance" / "acceptance.json"
    record = load_json(record_path)
    record["evidence_fingerprint"] = sha(data)
    write_json(record_path, record)


def requirement_obligation_mismatch(package, lab):
    requirement = load_json(lab.requirement)
    requirement["obligation_id"] = f"clamp_nonnegative:postcondition:{'0' * 64}"
    path = package.parent / "requirement.json"
    write_json(path, requirement)
    return {"requirement": path}


def evidence_obligation_mismatch(package, lab):
    rewrite_evidence(
        package,
        lambda e: e.update(obligation_id=f"clamp_nonnegative:postcondition:{'0' * 64}"),
    )


def unsupported_correspondence_status(package, lab):
    rewrite_evidence(
        package, lambda e: e["correspondence"].update(status="unsupported")
    )


def unsupported_source_construct(package, lab):
    bundle = package / "correspondence"
    source_path = bundle / "source.mm"
    source = replace_once(source_path.read_bytes(), b"{ x }", b"{ x + 0 }")
    source_path.write_bytes(source)
    source_digest = sha(source)
    contract_path = bundle / "semantic-contract.json"
    contract = load_json(contract_path)
    contract["source_sha256"] = source_digest
    contract_bytes = write_json(contract_path, contract)
    manifest_path = bundle / "correspondence-manifest.json"
    manifest = load_json(manifest_path)
    manifest["source"] = {"sha256": source_digest, "size_bytes": len(source)}
    manifest["semantic_contract"] = {
        "sha256": sha(contract_bytes),
        "size_bytes": len(contract_bytes),
    }
    write_json(manifest_path, manifest)
    rewrite_capture(package, "source.mm", "source", source)
    rewrite_evidence(package, lambda e: e["subject"].update(sha256=source_digest))
    requirement = load_json(lab.requirement)
    requirement["subject_sha256"] = source_digest
    req_path = package.parent / "requirement.json"
    write_json(req_path, requirement)
    return {"requirement": req_path}


def requirement_allows_unsupported(package, lab):
    requirement = load_json(lab.requirement)
    requirement["correspondence_status"] = ["validated", "unsupported"]
    path = package.parent / "requirement.json"
    write_json(path, requirement)
    return {"requirement": path}


def stale_tool_version(package, lab):
    policy = load_json(lab.policy)
    policy["tool"]["version"] = "1.6.0-pinned"
    path = package.parent / "policy.json"
    write_json(path, policy)
    return {"policy": path}


def stale_adapter_version(package, lab):
    policy = load_json(lab.policy)
    policy["adapter"]["version"] = "999"
    path = package.parent / "policy.json"
    write_json(path, policy)
    return {"policy": path}


def stale_checker_pin(package, lab):
    artifact_policy = load_json(lab.artifact_policy)
    artifact_policy["checker"]["executable_sha256"] = "0" * 64
    path = package.parent / "artifact-policy.json"
    write_json(path, artifact_policy)
    return {"artifact_policy": path}


def stale_signature_pin(package, lab):
    artifact_policy = load_json(lab.artifact_policy)
    artifact_policy["checker"]["signature_manifest_sha256"] = "0" * 64
    path = package.parent / "artifact-policy.json"
    write_json(path, artifact_policy)
    return {"artifact_policy": path}


def missing_producer_authenticity_exclusion(package, lab):
    def change(evidence):
        exclusions = evidence["exclusions"]
        if "no_producer_authenticity_or_freshness" not in exclusions:
            raise RuntimeError("mutation target is absent")
        evidence["exclusions"] = [
            item
            for item in exclusions
            if item != "no_producer_authenticity_or_freshness"
        ]

    rewrite_evidence(package, change)


MUTATIONS = {
    "valid-chain": lambda package, lab: None,
    "mutated-source": mutated_source,
    "weakened-solver-input": weakened_solver_input,
    "weakened-input-used-consistently": weakened_input_used_consistently,
    "tampered-proof-artifact": tampered_proof_artifact,
    "proof-witness-digest-mismatch": proof_witness_digest_mismatch,
    "report-witness-digest-mismatch": report_witness_digest_mismatch,
    "report-witness-missing": report_witness_missing,
    "forged-validation-report": forged_validation_report,
    "downgraded-correspondence-status": downgraded_correspondence_status,
    "self-report-without-validation-report": self_report_without_validation_report,
    "missing-proof-artifact": missing_proof_artifact,
    "extra-package-member": extra_package_member,
    "requirement-also-allows-assumed": requirement_also_allows_assumed,
    "core-rejects-other-subject": core_rejects_other_subject,
    "unpinned-validator": unpinned_validator,
    "incomplete-artifact-capture": incomplete_artifact_capture,
    "truncated-proof-artifact": truncated_proof_artifact,
    "empty-proof-artifact": empty_proof_artifact,
    "conflicting-evidence-result": conflicting_evidence_result,
    "conflicting-acceptance-record": conflicting_acceptance_record,
    "conflicting-acceptance-evidence": conflicting_acceptance_evidence,
    "requirement-obligation-mismatch": requirement_obligation_mismatch,
    "evidence-obligation-mismatch": evidence_obligation_mismatch,
    "unsupported-correspondence-status": unsupported_correspondence_status,
    "unsupported-source-construct": unsupported_source_construct,
    "requirement-allows-unsupported": requirement_allows_unsupported,
    "stale-tool-version": stale_tool_version,
    "stale-adapter-version": stale_adapter_version,
    "stale-checker-pin": stale_checker_pin,
    "stale-signature-pin": stale_signature_pin,
    "missing-producer-authenticity-exclusion": missing_producer_authenticity_exclusion,
}


def expected_reasons(case: dict, stand_in_checker: bool) -> list[str]:
    reasons = case["failure_reasons"]
    if not stand_in_checker:
        reasons = reasons + case.get("real_checker_failure_reasons", [])
    return sorted(reasons)


def run_matrix(args: argparse.Namespace) -> dict:
    cases = load_json(MATRIX)["cases"]
    if [case["id"] for case in cases] != list(MUTATIONS):
        raise RuntimeError("matrix.json and the mutations disagree")
    with tempfile.TemporaryDirectory(prefix="mumei-demo-external-") as temporary:
        lab = Lab(Path(temporary).resolve(), args)
        results = []
        for case in cases:
            workspace = lab.root / "cases" / case["id"]
            package = workspace / "package"
            shutil.copytree(lab.package, package)
            overrides = MUTATIONS[case["id"]](package, lab) or {}
            report = lab.gate(
                package,
                overrides.get("policy", lab.policy),
                overrides.get("requirement", lab.requirement),
                overrides.get("artifact_policy", lab.artifact_policy),
            )
            matched = report["outcome"] == case["outcome"] and sorted(
                report["failure_reasons"]
            ) == expected_reasons(case, lab.stand_in_checker)
            results.append({"id": case["id"], "matched": matched, "report": report})
        return {
            "checker": "stand-in-replay"
            if lab.stand_in_checker
            else "caller-supplied",
            "checker_sha256": sha(lab.checker.read_bytes()),
            "solver": "recorded-replay",
            "matched": all(result["matched"] for result in results),
            "cases": results,
        }


def load_repos_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--mumei-agent-repo",
        type=Path,
        help="Default: MUMEI_AGENT_REPO (repos.env, then environment), then the sibling checkout.",
    )
    parser.add_argument(
        "--mumei-agent-python",
        type=Path,
        help="Default: MUMEI_AGENT_PYTHON (repos.env, then environment), then the agent .venv, then this Python.",
    )
    parser.add_argument(
        "--mumei-bin",
        type=Path,
        help="Default: MUMEI_BIN (repos.env, then environment), then the release or debug build under MUMEI_REPO.",
    )
    parser.add_argument(
        "--ethos-bin", type=Path, help="Real Ethos; omit for the stand-in checker."
    )
    parser.add_argument(
        "--cpc-signature-root", type=Path, help="Required with --ethos-bin."
    )
    parser.add_argument("--json", action="store_true", help="Print full reports.")
    return parser


def parse_args(argv=None) -> argparse.Namespace:
    parser = build_parser()
    args = parser.parse_args(argv)
    if (args.ethos_bin is None) != (args.cpc_signature_root is None):
        parser.error("--ethos-bin and --cpc-signature-root go together")
    repos = load_repos_env(ROOT / "repos.env")
    if args.mumei_agent_repo is None:
        args.mumei_agent_repo = Path(
            repos.get("MUMEI_AGENT_REPO")
            or os.environ.get("MUMEI_AGENT_REPO")
            or ROOT.parent / "mumei-agent"
        )
    if args.mumei_bin is None:
        mumei = Path(
            repos.get("MUMEI_REPO")
            or os.environ.get("MUMEI_REPO")
            or ROOT.parent / "mumei"
        )
        target = mumei / "target"
        build = target / "release" / "mumei"
        if not build.is_file():
            build = target / "debug" / "mumei"
        args.mumei_bin = Path(
            repos.get("MUMEI_BIN") or os.environ.get("MUMEI_BIN") or build
        )
    if args.mumei_agent_python is None:
        venv = args.mumei_agent_repo / ".venv" / "bin" / "python"
        fallback = venv if venv.is_file() else Path(sys.executable)
        args.mumei_agent_python = Path(
            repos.get("MUMEI_AGENT_PYTHON")
            or os.environ.get("MUMEI_AGENT_PYTHON")
            or fallback
        )
    for name in ("mumei_agent_repo", "mumei_bin", "ethos_bin", "cpc_signature_root"):
        value = getattr(args, name)
        if value is not None:
            setattr(args, name, value.resolve())
    # A virtualenv interpreter must stay a symlink to find its packages.
    args.mumei_agent_python = args.mumei_agent_python.absolute()
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    try:
        summary = run_matrix(args)
    except (
        KeyError,
        OSError,
        RuntimeError,
        ValueError,
        subprocess.TimeoutExpired,
    ) as exc:
        print(f"external-verifier-controls: {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(summary, indent=2, sort_keys=True))
    else:
        print(f"solver: {summary['solver']}; checker: {summary['checker']}")
        for result in summary["cases"]:
            report = result["report"]
            status = "PASS" if result["id"] == "valid-chain" else "REJECTED"
            if not result["matched"]:
                status = "FAIL"
            reasons = ",".join(report["failure_reasons"]) or "-"
            print(f"{status:8} {result['id']:40} {report['outcome']:15} {reasons}")
    return 0 if summary["matched"] else 1


if __name__ == "__main__":
    sys.exit(main())
