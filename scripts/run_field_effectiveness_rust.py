#!/usr/bin/env python3
"""Measure contract discrimination on three frozen Rust scalar projections."""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

if __package__:
    from .run_reference_flow import (
        EXPECTED, FlowError, canonical_entry, certificate_id, digest, evidence_bytes, run, verdict, write_json,
    )
else:
    from run_reference_flow import (
        EXPECTED, FlowError, canonical_entry, certificate_id, digest, evidence_bytes, run, verdict, write_json,
    )

FIXTURES = (
    Path(__file__).resolve().parents[1]
    / "docs/analysis/evidence/2027-01-02-field-effectiveness-go-rust/rust_scalar_pairs/fixtures"
)
PAIRS = ("margin_collateral", "fee_within_cap", "inclusive_window")
FLAGS = {
    "reviewed": ("--proof-cert", "--output", "certificate.json", "--enable-vacuity-check"),
    "resource_limited": ("--verifier-resource-limit", "1"),
}


def inputs(path: Path) -> dict[str, str]:
    good = (path / "good.mm").read_text(encoding="utf-8")
    bad = (path / "bad.mm").read_text(encoding="utf-8")
    ensures = re.search(r"^  ensures: (.+);$", good, re.MULTILINE)
    body = re.compile(r"^  body: (.+);$", re.MULTILINE)
    bad_body = body.search(bad)
    if not ensures or not bad_body or body.sub(bad_body[0], good) != bad or good == bad:
        raise FlowError(f"{path.name}: expected the buggy projection to change only the body")
    start, end = ensures.span(1)
    return {
        "reviewed": good,
        "buggy_projection": bad,
        "weak_control": good[:start] + "true" + good[end:],
        "overstrict_control": good[:start] + f"result == ({bad_body[1]})" + good[end:],
        "resource_limited": good,
        "unsupported_profile": body.sub(r"  semantics: bogus;\n\g<0>", good),
    }


def measure(core: Path, output: Path) -> dict:
    frozen = {pair: inputs(FIXTURES / pair) for pair in PAIRS}
    output = canonical_entry(output)
    output.mkdir()
    cases = {}
    for pair, variants in frozen.items():
        case_dir = output / pair
        case_dir.mkdir()
        attempts = {}
        certificate = None
        for control, source in variants.items():
            flags = FLAGS.get(control, ())
            filename = f"{control}.mm"
            with tempfile.TemporaryDirectory(prefix="rust-scalar-") as temp:
                work = Path(temp)
                (work / filename).write_text(source, encoding="utf-8")
                process = run(core, work, core, "verify", filename, "--json", *flags)
                verifier = verdict(process, atom=pair, weak_control=control == "weak_control")
                proof_path = work / "certificate.json"
                if control == "reviewed" and (proof_path.exists() or proof_path.is_symlink()):
                    proof_bytes = evidence_bytes(work, proof_path.name)
                    with (case_dir / proof_path.name).open("xb") as stream:
                        stream.write(proof_bytes)
            state = {
                ("weak_control", "proven"): "vacuous_or_weak",
                ("overstrict_control", "refuted"): "overstrict",
            }.get((control, verifier), verifier)
            raw_path = case_dir / f"{control}.json"
            write_json(raw_path, {"input": source, "options": list(flags), "process": process})
            attempts[control] = {
                "state": state, "verifier": verifier, "raw": raw_path.relative_to(output).as_posix(),
            }
        if attempts["reviewed"]["verifier"] == "proven" and (case_dir / "certificate.json").is_file():
            certificate = certificate_id((case_dir / "certificate.json").read_bytes(), name=pair)
        cases[pair] = {"source_correspondence": "unchecked", "certificate": certificate, "attempts": attempts}
    report = {"schema": "mumei-demo.field-effectiveness-rust/v1", "pairs": cases}
    write_json(output / "rust_pairs_results.json", report)
    manifest = "".join(
        f"{digest(path.read_bytes())}  {path.relative_to(output).as_posix()}\n"
        for path in sorted(output.rglob("*.json"))
    )
    (output / "SHA256SUMS").write_text(manifest, encoding="utf-8")
    for pair, case in cases.items():
        states = {name: row["state"] for name, row in case["attempts"].items()}
        if states != EXPECTED or not case["certificate"] or not case["certificate"]["z3_version"]:
            raise FlowError(f"{pair}: unexpected verifier states or missing certificate; inspect rust_pairs_results.json")
    return report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", type=Path, default=None, required=True)
    parser.add_argument("--output", type=Path, default=None, required=True, help="New measurement directory")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        report = measure(args.mumei_bin.absolute(), args.output.absolute())
    except FlowError as error:
        print(f"Rust scalar measurement: {error}", file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        print(f"Rust scalar measurement: {type(error).__name__}; check inputs and output location.", file=sys.stderr)
        return 1
    print(f"Rust scalar measurement: {len(report['pairs'])} pairs, {len(EXPECTED)} controls per pair.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
