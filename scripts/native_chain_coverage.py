"""Recompute a pinned Mumei chain-coverage report without running verification."""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path, PurePosixPath

SCHEMA = "mumei.chain-coverage/v1"
STAGES = {
    "source": "no scoped source verdict",
    "hir_mir": "no pinned HIR/MIR identities",
    "llvm_tv": "no pinned LLVM TV evidence",
    "machine_lift": "no pinned machine TV evidence",
    "independent_semantics": "no pinned independent instruction evidence",
    "native_acceptance": "no pinned object acceptance evidence",
}
PROFILES = {
    "mumei.native-bundle/v1": "single",
    "mumei.native-bundle/v2": "single",
    "mumei.native-module-bundle/v1": "module",
    "mumei.native-module-bundle/v2": "module",
    "mumei.native-multifile-bundle/v1": "multifile",
    "mumei.native-multifile-bundle/v2": "multifile",
    "mumei.native-single-writable-loan-bundle/v1": "loan",
}
COMPONENTS = {"llvm_ir": "program.ll", "object": "program.o", "certificate": "proof-cert.json", "executable": "program"}
LLVM_SCHEMAS = {
    "single": "mumei.native-consumer-evidence/v1",
    "module": "mumei.native-module-consumer-evidence/v1",
    "multifile": "mumei.native-multifile-consumer-evidence/v1",
}
MAX_BYTES = 32 * 1024 * 1024


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def sha256(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def read(path: Path) -> bytes:
    require(path.is_file() and not path.is_symlink(), f"not a regular evidence file: {path}")
    with path.open("rb") as stream:
        data = stream.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, f"oversized evidence file: {path}")
    return data


def unique_object(pairs: list[tuple]) -> dict:
    value = dict(pairs)
    require(len(value) == len(pairs), "duplicate key in coverage or evidence")
    return value


def decode(raw: bytes) -> dict:
    def reject_constant(value: str):
        raise ValueError(f"non-finite JSON constant: {value}")

    result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=reject_constant)
    require(isinstance(result, dict), "expected a JSON object in coverage or evidence")
    return result


def pinned(path: Path, digest: str) -> bytes:
    raw = read(path)
    require(sha256(raw) == digest, f"digest mismatch: {path}")
    return raw


def identity(raw: bytes) -> dict:
    return {"sha256": sha256(raw), "bytes": len(raw)}


def member_path(directory: Path, name: str) -> Path:
    relative = PurePosixPath(name)
    require(
        relative.as_posix() == name and 0 < len(relative.parts) <= 16
        and name.endswith(".mm")
        and all(part and not part.startswith(".") and not any(c in part for c in "\\:\0")
                for part in name.removesuffix(".mm").split("/")),
        "invalid source member path",
    )
    for part in relative.parts:
        directory = directory / part
        require(not directory.is_symlink(), "symlink in source closure")
    return directory


def source_inputs(record: dict, family: str, bundle: Path, source: Path) -> tuple[str, dict]:
    raw = read(source)
    if family == "loan":
        require(identity(raw) == record["source"], "loan source identity mismatch")
        return sha256(raw), {}
    digest = record["source"]["source_sha256"]
    if family != "multifile":
        require(sha256(raw) == digest, "root source digest mismatch")
        return digest, {}
    members = record["sources"]
    root = record["source_files"]["root"]
    root_name = source.name.removesuffix(".mm") + ".mm"
    require(root == root_name and root in members and 0 < len(members) <= 64, "invalid root or source member set")
    require(not (bundle / "sources").is_symlink(), "symlink in bundled source closure")
    archived = bundle / "sources"
    require({path.relative_to(archived).as_posix() for path in archived.rglob("*") if not path.is_dir() or path.is_symlink()}
            == members.keys(), "bundled source closure member set mismatch")
    for name, expected in members.items():
        working = raw if name == root else read(member_path(source.parent, name))
        bundled = read(member_path(bundle / "sources", name))
        require(identity(working) == expected == identity(bundled), f"source closure mismatch: {name}")
    return digest, {name: pin["sha256"] for name, pin in members.items()}


def cell(status: str, reason: str, *, evidence: tuple | None = None, profile=None, domain=None, z3_version=None) -> dict:
    return {
        "status": status, "reason": reason,
        "evidence": dict(zip(("kind", "sha256", "entry"), evidence, strict=True)) if evidence else None,
        "profile": profile, "domain": domain, "z3_version": z3_version,
    }


def report_cell(status: str, reason: str, report: dict, ref: tuple) -> dict:
    profile, domain = report["scope"], report["input_domain"]
    require(isinstance(profile, str) and bool(profile) and isinstance(domain, str) and bool(domain),
            "invalid evidence scope or domain")
    return cell(status, reason, evidence=ref, profile=profile, domain=domain, z3_version=report.get("z3_version"))


def llvm_entries(report: dict, result: dict, llvm_sha: str) -> dict:
    entries: dict = {}
    for entry in report["evidence"]:
        require(entry["schema_version"] == "mumei.verification-evidence/v1", "unsupported LLVM evidence record schema")
        obligation = entry["obligation_id"]
        if not obligation.endswith("_source_to_llvm_user_body"):
            continue
        atom = obligation.removesuffix("_source_to_llvm_user_body")
        require(atom not in entries, f"duplicate LLVM claim for {atom}")
        require(
            entry["subject"]["sha256"] == llvm_sha
            and entry["specification"] == {"id": f"native-source.mm#{atom}.body", "sha256": result["source_sha256"]}
            and entry["semantics"]["target_triple"] == result["target_triple"]
            and (entry["method"], entry["execution"], entry["result"], entry["correspondence"]["status"])
            == ("deductive_proof", "completed", "established", "validated"),
            f"invalid or unbound LLVM TV claim for {atom}",
        )
        entries[atom] = entry
    return entries


def machine_cells(row: dict, report: dict, digest: str, symbol: str) -> None:
    row["machine_lift"] = cell("unchecked", "no per-function machine TV outcome")
    row["independent_semantics"] = cell("unchecked", "no per-function independent instruction evidence")
    claim = report["functions"].get(symbol, {})
    outcome = claim.get("outcome")
    if outcome is not None:
        reason = claim.get("reason", outcome)
        require(isinstance(reason, str), "invalid Machine-TV reason")
        if outcome == "equivalent_within_profile":
            status = "verified" if report.get("solver_policy") == "admitted" else "unchecked"
            if status == "unchecked":
                reason = "machine TV solver admission was not established by this report"
        elif outcome == "unknown":
            status = "unknown"
        elif outcome == "outside_profile":
            status = "unchecked" if reason in {"independent_semantics_mismatch", "independent_semantics_unchecked"} else "not_applicable"
        elif outcome == "different":
            status = "unchecked"
        else:
            raise ValueError("unrecognized Machine-TV outcome")
        row["machine_lift"] = report_cell(status, reason, report, ("machine_tv", digest, symbol))
    independent = report.get("independent_semantics", {})
    claim = independent.get("functions", {}).get(symbol, {})
    if "status" in claim:
        checked = claim.get("checked_instruction_count")
        unchecked = claim.get("unchecked_instruction_count")
        mismatch = claim.get("mismatch_count")
        require(all(type(count) is int and count >= 0 for count in (checked, unchecked, mismatch)),
                "invalid independent semantics instruction counts")
        verified = claim["status"] == "checked_all" and checked > 0 and unchecked == mismatch == 0
        row["independent_semantics"] = cell(
            "verified" if verified else "unchecked", claim["status"],
            evidence=("independent_semantics", digest, symbol), profile=independent["mode"],
            domain="lifted_instruction_observables_only", z3_version=report.get("z3_version"),
        )


def verify_coverage(
    matrix_pin: tuple[Path, str], bundle: Path, source: Path, build_id: str,
    *, llvm: tuple[Path, str] | None = None, machine: tuple[Path, str] | None = None,
    acceptance: tuple[Path, str] | None = None,
) -> dict:
    actual = decode(pinned(*matrix_pin))
    require(actual.get("schema_version") == SCHEMA, "unsupported chain coverage schema")
    record = decode(pinned(bundle / "native-bundle.json", build_id))
    family = PROFILES.get(record.get("schema"))
    require(family is not None, "unsupported native bundle schema")
    source_sha, members = source_inputs(record, family, bundle, source)
    require(set(record["files"]) == set(COMPONENTS), "invalid bundle component set")
    certificate = None
    for role, name in COMPONENTS.items():
        raw = read(bundle / name)
        require(identity(raw) == record["files"][role], f"bundle component digest mismatch: {name}")
        if role == "certificate":
            certificate = decode(raw)
    binding = record["source"]
    profile = record["profile"]
    source_profile = profile if family == "loan" else binding["source_profile"]
    toolchain = record["object_build"]
    result = {
        "schema_version": SCHEMA, "native_bundle_build_id": build_id, "source_sha256": source_sha,
        "source_inputs": members, "bundle_profile": profile, "source_profile": source_profile,
        "llvm_version": toolchain["llvm_version"], "target_triple": toolchain["target_triple"], "atoms": {},
    }
    llvm_sha = record["files"]["llvm_ir"]["sha256"]
    cert_sha = record["files"]["certificate"]["sha256"]
    atoms = {} if family == "loan" else {"main": binding} if family == "single" else binding["atoms"]
    require(not (family == "loan" and any((llvm, machine, acceptance))), "ordinary native evidence is outside the loan profile")
    require(not ((machine or acceptance) and profile.endswith("/v31") and family in {"module", "multifile"}),
            "machine evidence is outside the bounded-aggregate profile")

    llvm_claims = {}
    if llvm:
        report = decode(pinned(*llvm))
        require(report["schema_version"] == LLVM_SCHEMAS[family] and report["build_id"] == build_id
                and report["acceptance"] == "not_evaluated", "invalid or unbound LLVM TV report")
        llvm_claims = llvm_entries(report, result, llvm_sha)
        require(llvm_claims.keys() <= atoms.keys(), "LLVM evidence names an atom outside the bundle")
    machine_report = {}
    if machine:
        machine_report = decode(pinned(*machine))
        require(machine_report["schema_version"] == "mumei.machine-code-tv/v1"
                and machine_report["build_id"] == build_id and isinstance(machine_report["functions"], dict),
                "invalid or unbound Machine-TV report")
        if "solver_policy" in machine_report:
            require(machine_report["solver_policy"] in {"admitted", "unchecked_untested_z3"}
                    and isinstance(machine_report.get("z3_version"), str), "invalid Machine-TV solver policy")
    accept_report = {}
    if acceptance:
        accept_report = decode(pinned(*acceptance))
        schema = accept_report["schema_version"]
        require(
            schema in {"mumei.native-evidence-acceptance/v1", "mumei.native-evidence-acceptance/v2"}
            and accept_report["build_id"] == build_id and accept_report["llvm_sha256"] == llvm_sha
            and accept_report["object_sha256"] == record["files"]["object"]["sha256"]
            and accept_report["accepted"] is True and accept_report["acceptance"] == "evaluated"
            and accept_report["scope"] in {"native_bundle_object_translation_correspondence",
                                           "native_bundle_object_translation_correspondence_without_object_link"}
            and re.fullmatch(r"[0-9a-f]{64}", accept_report["evidence_fingerprint"]) is not None
            and ("z3_version" not in accept_report if schema.endswith("/v1")
                 else re.fullmatch(r"\d+(\.\d+){3}", accept_report["z3_version"]) is not None),
            "invalid or unbound native object acceptance",
        )

    for atom in certificate["atoms"]:
        name = atom["name"]
        require(name not in result["atoms"], "duplicate certificate atom")
        row = {stage: cell("unchecked", reason) for stage, reason in STAGES.items()}
        row.update(requires=atom["requires"], hir_sha256=None, mir_sha256=None)
        if name in atoms:
            pin = atoms[name]
            require(atom["status"] == "verified" and atom["z3_check_result"] == "unsat"
                    and atom["content_hash"] == pin["atom_content_hash"], "unbound or unverified source certificate atom")
            row.update(hir_sha256=pin["hir_sha256"], mir_sha256=pin["mir_sha256"])
            row["source"] = cell(
                "verified", "producer certificate records verified / unsat; not replayed",
                evidence=("proof-cert.json", cert_sha, name), profile=source_profile,
                domain={"requires": row["requires"]}, z3_version=certificate["z3_version"],
            )
            row["hir_mir"] = cell(
                "unchecked", "HIR/MIR fingerprints match rebuilt identities; no semantic equivalence check",
                evidence=("native-bundle.json", build_id, name), profile=source_profile,
                domain="compiler_local_identity_only",
            )
        if llvm and name in llvm_claims:
            entry = llvm_claims[name]
            row["llvm_tv"] = cell(
                "verified", "source-to-LLVM user-body correspondence within recorded profile",
                evidence=("llvm_tv", llvm[1], entry["obligation_id"]), profile=entry["semantics"]["profile"],
                domain={"requires": row["requires"], "scope": entry["scope"]},
                z3_version=entry["provenance"]["tool"]["version"],
            )
        symbol = "__mumei_user_main" if name == "main" else name
        if machine:
            machine_cells(row, machine_report, machine[1], symbol)
        if acceptance and accept_report["functions"].get(symbol, {}).get("outcome") == "equivalent_within_profile":
            ref = ("object_acceptance", acceptance[1], symbol)
            row["native_acceptance"] = report_cell(
                "verified", "accepted within the descriptor's object scope", accept_report, ref,
            )
            if row["machine_lift"]["status"] != "verified":
                row["machine_lift"] = report_cell("verified", "equivalent_within_profile", accept_report, ref)
        if family == "loan":
            for stage, label in (("llvm_tv", "LLVM TV"), ("machine_lift", "machine TV"),
                                 ("independent_semantics", "independent instruction semantics")):
                row[stage] = cell("not_applicable", f"ordinary {label} does not cover the single writable loan profile")
        result["atoms"][name] = row
    require(family == "loan" or atoms.keys() == result["atoms"].keys(), "bundle and certificate atom sets differ")
    for name, row in result["atoms"].items():
        require(row == actual.get("atoms", {}).get(name), f"chain coverage row mismatch: {name}")
    require(json.dumps(result, sort_keys=True) == json.dumps(actual, sort_keys=True),
            "chain coverage schema or binding mismatch")
    return result
