#!/usr/bin/env python3
"""Produce and independently recheck the debit-authorization reference evidence."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import shutil
import sys
import tempfile
from pathlib import Path

if __package__:
    from .evidence_containment import UntrustedSourceRefused, closed_read_bytes
    from .run_lane_d_field_bench import child_environment, run_command
else:
    from evidence_containment import UntrustedSourceRefused, closed_read_bytes
    from run_lane_d_field_bench import child_environment, run_command

SCENARIO = Path(__file__).resolve().parents[1] / "scenarios/reference_flow"
ATOM = "mayDebit"
PARAMS = [{"name": "balance", "type": "i64"}, {"name": "amount", "type": "i64"}]
SIGNATURE = "atom mayDebit(balance: i64, amount: i64) -> bool"
BODY = "amount > 0 && amount <= balance"
CONTROL_BODY = "amount > 0 && amount < balance"
FILES = (
    "debit.go", "intent.md", "spec.json", "generated.mm", "reviewed.mm",
    "review.diff", "certificate.json", "producer.json",
)
EXPECTED = {
    "weak_control": "vacuous_or_weak",
    "reviewed": "proven",
    "buggy_projection": "refuted",
    "overstrict_control": "overstrict",
    "resource_limited": "unknown",
    "unsupported_profile": "unsupported",
}


class FlowError(ValueError):
    pass


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def canonical_entry(path: Path) -> Path:
    path = path.absolute()
    try:
        return path.parent.resolve(strict=True) / path.name
    except RuntimeError as error:
        raise FlowError("evidence root parent cannot be resolved") from error


def evidence_bytes(root: Path, name: str) -> bytes:
    try:
        return closed_read_bytes(canonical_entry(root) / name)
    except UntrustedSourceRefused as error:
        raise FlowError("evidence inputs must be regular files without symlinks") from error


def write_json(path: Path, value: dict) -> None:
    with path.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def document(raw: str | bytes) -> dict:
    try:
        value = json.loads(raw)
    except (ValueError, UnicodeError):
        return {}
    return value if isinstance(value, dict) else {}


def run(binary: Path, work: Path, core: Path, *args: str) -> dict:
    return run_command(
        [str(binary), *args], work, child_environment(work, core), work,
        redactions=(str(binary.parent), str(Path.home())),
    )


def module(ensures: str, *, body: str = BODY, semantics: str = "") -> str:
    return f"{SIGNATURE}\n  requires: true;\n  ensures: {ensures};\n{semantics}  body: {body};\n"


def generation(spec: dict) -> str:
    atoms = spec.get("atoms")
    if not isinstance(atoms, list) or len(atoms) != 1 or not isinstance(atoms[0], dict):
        raise FlowError("expected one extracted Go atom")
    atom = atoms[0]
    identity = atom.get("name"), atom.get("inputs"), atom.get("return_type"), atom.get("effects")
    if identity != (ATOM, PARAMS, "bool", []):
        raise FlowError("extracted atom does not match the reviewed signature/effect boundary")
    if (atom.get("requires"), atom.get("ensures")) != ("true", "true"):
        raise FlowError("the deterministic extraction no longer matches the declared weak baseline")
    return module(atom["ensures"])


def verdict(result: dict, *, weak_control: bool = False, atom: str = ATOM) -> str:
    if result["process_status"] == "timeout":
        return "unknown"
    raw = document(result["stdout"])
    code = result["exit_code"]
    if result["process_status"] != "exited" or code is None or raw.get("exit_code") != code:
        return "unchecked"
    diagnostics = raw.get("diagnostics")
    if not isinstance(diagnostics, list) or not all(isinstance(d, dict) for d in diagnostics):
        return "unchecked"
    outcome = raw.get("outcome_class")
    status = raw.get("status")
    if code != 0:
        if outcome in ("unsupported", "unsupported_fragment") or any(
            str(d.get("message", "")).startswith(
                f"Verification Error: atom '{atom}' declares an unknown semantics mode "
            )
            for d in diagnostics
        ):
            return "unsupported"
        if outcome in ("unknown", "timeout", "resource_limit") and status in ("failed", "inconclusive"):
            return "unknown"
    if raw.get("atom") != atom or raw.get("context_reachability") != "reachable":
        return "unchecked"
    clauses = raw.get("ensures_outcomes")
    if code == 0 and status == "success" and outcome == "passed" and not diagnostics:
        if weak_control:
            return "proven" if clauses == [] else "unchecked"
        if (
            isinstance(clauses, list) and len(clauses) == 1
            and isinstance(clauses[0], dict) and clauses[0].get("outcome") == "proved"
            and isinstance(clauses[0].get("clause"), str)
            and clauses[0]["clause"].strip() not in ("", "true")
        ):
            return "proven"
    if code == 1 and status == "failed" and outcome == "refuted":
        return "refuted"
    return "unchecked"


def certificate_id(raw: bytes, *, name: str = ATOM) -> dict:
    cert = document(raw)
    entries = cert.get("atoms")
    certificate_hash = cert.get("certificate_hash")
    if (
        cert.get("all_verified") is not True
        or not isinstance(certificate_hash, str)
        or not re.fullmatch(r"[a-f0-9]{64}", certificate_hash)
        or not isinstance(entries, list)
        or len(entries) != 1
        or not isinstance(entries[0], dict)
    ):
        raise FlowError("missing or incomplete reviewed proof certificate")
    atom = entries[0]
    if (atom.get("name"), atom.get("status"), atom.get("z3_check_result"), atom.get("encoding")) != (
        name, "verified", "unsat", "int",
    ):
        raise FlowError("reviewed certificate must record a Z3 discharge in the integer profile")
    return {
        "certificate_hash": certificate_hash, "sha256": digest(raw),
        "atom": name, "integer_encoding": atom["encoding"], "z3_version": cert.get("z3_version"),
    }


def produce(core: Path, agent: Path, output: Path, *, agent_module: bool = False) -> dict:
    output = canonical_entry(output)
    output.mkdir()
    for name in ("debit.go", "intent.md"):
        shutil.copyfile(SCENARIO / name, output / name)
    prefix = ("-m", "agent") if agent_module else ()
    extraction = run(agent, output, core, *prefix, "extract-spec", "--code-file", "debit.go",
                     "--code-language", "go", "--output", "spec.json")
    if extraction["exit_code"] != 0 or not (output / "spec.json").is_file():
        raise FlowError("deterministic extraction failed")
    generated = generation(document(evidence_bytes(output, "spec.json")))
    ensures = (SCENARIO / "reviewed.ensures").read_text(encoding="utf-8").strip()
    reviewed = module(ensures)
    (output / "generated.mm").write_text(generated, encoding="utf-8")
    (output / "reviewed.mm").write_text(reviewed, encoding="utf-8")
    delta = "".join(difflib.unified_diff(generated.splitlines(True), reviewed.splitlines(True),
                                         fromfile="generated.mm", tofile="reviewed.mm"))
    (output / "review.diff").write_text(delta, encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="reference-producer-") as tmp:
        work = Path(tmp)
        inputs = {
            "weak_control": generated,
            "reviewed": reviewed,
            "buggy_projection": module(ensures, body=CONTROL_BODY),
            "overstrict_control": module(ensures.replace("amount <= balance", "amount < balance")),
            "resource_limited": reviewed,
            "unsupported_profile": module(ensures, semantics="  semantics: bogus;\n"),
        }
        attempts = {}
        for name, source in inputs.items():
            filename = f"{name}.mm"
            (work / filename).write_text(source, encoding="utf-8")
            flags = {
                "reviewed": ("--proof-cert", "--output", "certificate.json", "--enable-vacuity-check"),
                "resource_limited": ("--verifier-resource-limit", "1"),
            }.get(name, ())
            process = run(core, work, core, "verify", filename, "--json", *flags)
            attempts[name] = {"input": source, "options": list(flags),
                              "verifier": verdict(process, weak_control=name == "weak_control"),
                              "process": process}
        cert_bytes = evidence_bytes(work, "certificate.json")
        with (output / "certificate.json").open("xb") as stream:
            stream.write(cert_bytes)
    attempts["weak_control"]["state"] = (
        "vacuous_or_weak" if attempts["weak_control"]["verifier"] == "proven" else attempts["weak_control"]["verifier"]
    )
    attempts["overstrict_control"]["state"] = (
        "overstrict" if attempts["overstrict_control"]["verifier"] == "refuted"
        else attempts["overstrict_control"]["verifier"]
    )
    for attempt in attempts.values():
        attempt.setdefault("state", attempt["verifier"])
    report = {
        "schema": "mumei-demo.reference-producer/v1",
        "extraction": {"mode": "deterministic_no_llm", "result": "extracted", "process": extraction},
        "generation": {"mode": "extracted_contract_on_manual_projection", "result": "candidate_generated"},
        "review_delta": "review.diff",
        "certificate": certificate_id(cert_bytes),
        "attempts": attempts,
        "assurance": {
            "proven": "reviewed .mm projection only, in the recorded integer profile",
            "assumed": "reviewed policy intent and trust in the recorded Mumei and Z3 toolchain",
            "bounded": "no bounded execution evidence claimed",
            "unknown": "resource-limited solver attempt",
            "unsupported": "intentionally unsupported semantic profile",
            "unchecked": "Go source to .mm projection correspondence and native/runtime behavior",
        },
    }
    write_json(output / "producer.json", report)
    manifest = "".join(f"{digest(evidence_bytes(output, name))}  {name}\n" for name in FILES)
    (output / "SHA256SUMS").write_text(manifest, encoding="utf-8")
    if {name: row["state"] for name, row in attempts.items()} != EXPECTED:
        raise FlowError("one or more verifier controls produced an unexpected state; inspect producer.json")
    return report


def consume(core: Path, bundle: Path, manifest_sha256: str, output: Path) -> dict:
    manifest = evidence_bytes(bundle, "SHA256SUMS")
    if digest(manifest) != manifest_sha256:
        raise FlowError("manifest digest does not match consumer pin")
    artifacts = {name: evidence_bytes(bundle, name) for name in FILES}
    actual = "".join(f"{digest(data)}  {name}\n" for name, data in artifacts.items())
    if actual.encode() != manifest:
        raise FlowError("artifact digest does not match manifest")
    cert = certificate_id(artifacts["certificate.json"])
    with tempfile.TemporaryDirectory(prefix="reference-consumer-") as tmp:
        work = Path(tmp)
        (work / "certificate.json").write_bytes(artifacts["certificate.json"])
        (work / "reviewed.mm").write_bytes(artifacts["reviewed.mm"])
        changed = artifacts["reviewed.mm"].decode().replace(f"body: {BODY};", f"body: {CONTROL_BODY};")
        if changed.encode() == artifacts["reviewed.mm"]:
            raise FlowError("stale-evidence negative control did not change the projection")
        (work / "changed.mm").write_text(changed, encoding="utf-8")

        def recheck(filename: str) -> dict:
            return run(core, work, core, "verify-cert", "--strict", "--require-z3-match", "certificate.json", filename)

        current, stale = recheck("reviewed.mm"), recheck("changed.mm")
        replay = run(core, work, core, "verify", "reviewed.mm", "--json", "--enable-vacuity-check")
    matched = (
        current["process_status"] == "exited" and current["exit_code"] == 0
        and "All verified: true" in current["stdout"].splitlines()
    )
    rejected = (
        stale["process_status"] == "exited" and stale["exit_code"] == 1
        and "All verified: false" in stale["stdout"].splitlines()
        and "no longer matches 'changed.mm'" in stale["stderr"]
    )
    replay_state = verdict(replay)
    report = {
        "schema": "mumei-demo.reference-consumer/v1",
        "manifest_sha256": manifest_sha256,
        "certificate": cert,
        "strict_recheck": {"state": "matched" if matched else "unchecked", "process": current},
        "changed_projection": {"state": "stale" if rejected else "unchecked",
                               "input": changed, "process": stale},
        "fresh_z3_replay": {"state": replay_state, "process": replay},
        "source_correspondence": "unchecked",
    }
    write_json(output, report)
    if not matched or not rejected or replay_state != "proven":
        raise FlowError("consumer checks did not establish the expected result; inspect the consumer report")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    producer, consumer = modes.add_parser("produce"), modes.add_parser("consume")
    for mode in (producer, consumer):
        mode.add_argument("--mumei-bin", type=Path, default=None, required=True)
        mode.add_argument("--output", type=Path, default=None, required=True)
    agent = producer.add_mutually_exclusive_group(required=True)
    agent.add_argument("--agent-python", type=Path, default=None, help="Interpreter with mumei-agent installed")
    agent.add_argument("--agent-bin", type=Path, default=None, help="mumei-agent executable")
    consumer.add_argument("--bundle", type=Path, default=None, required=True)
    consumer.add_argument("--manifest-sha256", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.mode == "produce":
            # Keep the interpreter's venv symlink so Python can find pyvenv.cfg.
            agent = (args.agent_python or args.agent_bin).expanduser().absolute()
            produce(args.mumei_bin.absolute(), agent, args.output.absolute(), agent_module=args.agent_python is not None)
            print("Reference producer: reviewed proof and distinct controls recorded.")
        else:
            consume(args.mumei_bin.absolute(), args.bundle.absolute(), args.manifest_sha256, args.output.absolute())
            print("Reference consumer: strict recheck matched, changed source rejected, fresh Z3 replay proven.")
    except FlowError as error:
        print(f"Reference flow: {error}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        print(f"Reference flow: {type(error).__name__}; check inputs, binaries and output location.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
