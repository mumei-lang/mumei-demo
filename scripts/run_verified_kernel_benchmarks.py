#!/usr/bin/env python3
"""Produce or independently recheck the bounded i64 kernel benchmark series."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from statistics import median

from evidence_containment import (
    OverwriteConflict,
    SymlinkTargetRefused,
    atomic_write_bytes,
    read_source_problem,
)

SCHEMA = "mumei-demo.verified-kernel-benchmarks/v1"
ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "proofs" / "high-performance-verified-benchmarks"
HEX = re.compile(r"[0-9a-f]{64}")
MAX_ARTIFACT_BYTES = 64 * 1024
REPEATS = 1024
SAMPLES = 7
ARMS = ("optimized", "baseline")
KERNELS = ("sum_odds", "interval_count")
SCALES = (16, 256, 4096)
VERIFY_FLAGS = ("--proof-cert", "--check-i64-overflow", "--disable-execution-log")


def _digest(raw):
    return hashlib.sha256(raw).hexdigest()


def _canonical(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False) + "\n").encode("utf-8")


def _unique_keys(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("duplicate JSON object key")
        obj[key] = value
    return obj


def _no_fraction(_):
    raise ValueError("floating-point and nonfinite JSON numbers are not allowed")


def _explicit_path(path):
    if ".." in path.parts:
        raise ValueError("parent traversal is not allowed in artifact paths")
    return path


def _read_artifact(path):
    if problem := read_source_problem(_explicit_path(path)):
        raise ValueError(problem)
    with path.open("rb") as source:
        raw = source.read(MAX_ARTIFACT_BYTES + 1)
    if len(raw) > MAX_ARTIFACT_BYTES:
        raise ValueError("raw result exceeds size limit")
    return raw


def _cases(kernel, scale):
    if kernel == "sum_odds":
        return [(n, 0, 0) for n in (0, 1, scale // 4, scale // 2, scale - 1, scale)]
    mid = scale // 2
    return [(0, 0, scale), (mid, mid, scale), (scale, 0, scale),
            (mid, 1, scale), (scale, 1, mid), (scale, mid, mid)]


def _fixture_outputs(kernel, cases):
    ideal, optimized, baseline = [], [], []
    for n, start, end in cases:
        if kernel == "sum_odds":
            ideal.append(sum(range(1, 2 * n, 2)))
            optimized.append(n * n)
            total = 0
            for i in range(n):
                total += 2 * i + 1
            baseline.append(total)
        else:
            ideal.append(len(set(range(n)).intersection(range(start, end))))
            limit = min(n, end)
            optimized.append(limit - start if limit > start else 0)
            total = 0
            for i in range(n):
                total += start <= i < end
            baseline.append(total)
    if ideal != optimized or ideal != baseline:
        raise ValueError(f"fixture output mismatch for {kernel}")
    return ideal, {"optimized": optimized, "baseline": baseline}


def _record(mode, sources, run=None, live=None):
    rows = []
    for kernel in KERNELS:
        for scale in SCALES:
            cases = _cases(kernel, scale)
            ideal, outputs = _fixture_outputs(kernel, cases)
            samples = None
            if run is not None:
                outputs, samples = run(kernel, cases)
                if any(outputs[arm] != ideal for arm in ARMS):
                    raise ValueError(f"native output mismatch for {kernel} at scale {scale}")
            rows.append({
                "kernel": kernel,
                "scale": scale,
                "inputs": [list(case) for case in cases],
                "ideal": ideal,
                "arms": {
                    arm: {"outputs": outputs[arm], "batch_ns": None if samples is None else samples[arm]}
                    for arm in ARMS
                },
            })
    return {
        "schema": SCHEMA,
        "mode": mode,
        "source_sha256": {name: _digest(raw) for name, raw in sources.items()},
        "calls_per_batch": None if mode == "fixture" else REPEATS * len(rows[0]["inputs"]),
        "live": live,
        "rows": rows,
    }


def _source_bytes():
    return {name: (SOURCES / name).read_bytes() for name in ("kernels.mm", "driver.c")}


def _tool(name):
    path = shutil.which(name)
    if path is None:
        raise ValueError("required live tool not found; see --help for prerequisites")
    return Path(path).absolute()


def _run(argv, cwd, *, input_text=None):
    result = subprocess.run(
        argv, cwd=cwd, input=input_text, capture_output=True, text=True, timeout=60,
        env={key: value for key, value in os.environ.items() if not key.startswith("MUMEI_")}
        | {"LC_ALL": "C"},
    )
    if result.returncode:
        raise ValueError(f"{Path(argv[0]).name} failed (exit {result.returncode})")
    return result.stdout


def _check_certificate(cert):
    if not isinstance(cert, dict) or cert.get("file") != "kernels.mm" or cert.get("all_verified") is not True:
        raise ValueError("Mumei certificate does not report successful source verification")
    atoms = cert.get("atoms")
    if not isinstance(atoms, list) or len(atoms) != len(KERNELS):
        raise ValueError("Mumei certificate has wrong atom inventory")
    verified = set()
    for atom in atoms:
        spec = atom["spec_validation_result"]
        if (
            atom["status"] != "verified" or atom["z3_check_result"] != "unsat"
            or atom["encoding"] != "int" or atom["dependencies"] != [] or atom["effects"] != []
            or spec["is_satisfiable"] is not True or spec["checked_requires"] is not True
            or spec["checked_ensures"] != 3
        ):
            raise ValueError("Mumei certificate has an unverified or unsupported atom")
        verified.add(atom["name"])
    if verified != set(KERNELS):
        raise ValueError("Mumei certificate has wrong atom inventory")
    return {name: "unsat" for name in KERNELS}


def _run_live(sources, mumei_name, llc_name, cc_name):
    mumei, llc, cc = map(_tool, (mumei_name, llc_name, cc_name))
    with tempfile.TemporaryDirectory(prefix="verified-kernel-benchmarks-") as temporary:
        work = Path(temporary)
        for name, raw in sources.items():
            (work / name).write_bytes(raw)
        _run([mumei, "verify", "kernels.mm", *VERIFY_FLAGS, "--output", "proof.json"], work)
        cert = json.loads((work / "proof.json").read_bytes(),
                          object_pairs_hook=_unique_keys, parse_constant=_no_fraction)
        verified = _check_certificate(cert)
        _run([mumei, "build", "kernels.mm", "--emit", "llvm-ir", "-o", "kernel"], work)
        objects = []
        for kernel in KERNELS:
            output = f"{kernel}.o"
            _run([llc, "-O2", "-filetype=obj", f"kernel_{kernel}.ll", "-o", output], work)
            objects.append(output)
        _run([cc, "-O2", "-std=c11", "-Wall", "-Wextra", "-Werror", "driver.c", *objects, "-o", "driver"], work)
        with mumei.open("rb") as binary:
            mumei_sha256 = hashlib.file_digest(binary, "sha256").hexdigest()
        metadata = {
            "system": platform.system(),
            "machine": platform.machine(),
            "kernel_release": platform.release(),
            "mumei_version": _run([mumei, "--version"], work).strip(),
            "z3_version": cert["z3_version"],
            "llc_version": _run([llc, "--version"], work).splitlines()[0].strip(),
            "cc_version": _run([cc, "--version"], work).splitlines()[0].strip(),
            "mumei_sha256": mumei_sha256,
            "executable_sha256": _digest((work / "driver").read_bytes()),
            "source_verification": verified,
        }

        def measure(kernel, cases):
            stdin = "".join(f"{n} {start} {end}\n" for n, start, end in cases)
            fields = _run([work / "driver", kernel], work, input_text=stdin).split()
            if len(fields) != 2 * (len(cases) + SAMPLES):
                raise ValueError(f"wrong native output or sample count for {kernel}")
            numbers = list(map(int, fields))
            n = len(cases)
            return (
                {"optimized": numbers[:n], "baseline": numbers[n:2 * n]},
                {"optimized": numbers[2 * n::2], "baseline": numbers[2 * n + 1::2]},
            )

        return _record("live", sources, run=measure, live=metadata)


def _check_live_metadata(metadata):
    text_fields = {"system", "machine", "kernel_release", "mumei_version", "z3_version", "llc_version", "cc_version"}
    digest_fields = {"mumei_sha256", "executable_sha256"}
    if (
        not isinstance(metadata, dict) or metadata.keys() != text_fields | digest_fields | {"source_verification"}
        or any(not isinstance(metadata[k], str) or not 0 < len(metadata[k]) <= 200
               or not metadata[k].isprintable() for k in text_fields)
        or any(not isinstance(metadata[k], str) or HEX.fullmatch(metadata[k]) is None for k in digest_fields)
        or metadata["source_verification"] != {name: "unsat" for name in KERNELS}
    ):
        raise ValueError("invalid live toolchain or source verification metadata")


def check_result(raw, expected_sha256, sources):
    if HEX.fullmatch(expected_sha256) is None or _digest(raw) != expected_sha256:
        raise ValueError("raw result SHA-256 mismatch")
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys,
                          parse_float=_no_fraction, parse_constant=_no_fraction)
    except RecursionError:
        raise ValueError("raw result nesting is too deep") from None
    if not isinstance(data, dict) or data.get("schema") != SCHEMA or data.get("mode") not in ("fixture", "live"):
        raise ValueError("invalid raw result schema or mode")
    mode = data["mode"]
    rows = data.get("rows")
    if not isinstance(rows, list) or len(rows) != len(KERNELS) * len(SCALES):
        raise ValueError("incorrect benchmark row inventory")
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("arms"), dict) or row["arms"].keys() != set(ARMS):
            raise ValueError("required optimized or baseline arm missing, or unknown arm present")
    expected = _record(mode, sources)
    if mode == "live":
        metadata = data.get("live")
        _check_live_metadata(metadata)
        expected["live"] = metadata
        for actual, wanted in zip(rows, expected["rows"], strict=True):
            for name in ARMS:
                arm = actual["arms"][name]
                samples = arm.get("batch_ns") if isinstance(arm, dict) else None
                if (not isinstance(samples, list) or len(samples) != SAMPLES
                        or any(type(ns) is not int or not 0 < ns < 2**63 for ns in samples)):
                    raise ValueError(f"invalid live timing samples for {name}")
                wanted["arms"][name]["batch_ns"] = samples
    if raw != _canonical(expected):
        raise ValueError("raw result differs from the canonical reproducible record")
    return data


def _print_summary(record, digest):
    print(f"SHA-256: {digest}")
    if record["mode"] == "fixture":
        print(f"fixture: {len(record['rows'])} rows matched; no native execution, verification or timings")
    else:
        print(f"live: {record['calls_per_batch']} calls per batch; recorded median batch ns (not replayed)")
        for row in record["rows"]:
            optimized, baseline = (median(row["arms"][arm]["batch_ns"]) for arm in ARMS)
            print(f"{row['kernel']} scale={row['scale']}: optimized={optimized} baseline={baseline}"
                  f" baseline/optimized={baseline / optimized:.2f}x")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--fixture", action="store_true", help="Generate deterministic Python-model evidence (no timings).")
    action.add_argument("--live", action="store_true", help="Verify Mumei source, compile to native code and time both arms.")
    action.add_argument("--check", type=Path, metavar="RESULT", help="Recheck a canonical raw result without executing it.")
    parser.add_argument("--output", type=Path, help="New artifact path (required for --fixture or --live; never overwritten).")
    parser.add_argument("--sha256", help="Independently trusted raw artifact digest (required for --check).")
    parser.add_argument("--mumei-bin", default="mumei", help="Mumei executable; live only (default: mumei).")
    parser.add_argument("--llc-bin", default="llc-17", help="LLVM code generator; live only (default: llc-17).")
    parser.add_argument("--cc-bin", default="cc", help="POSIX C compiler/linker; live only (default: cc).")
    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.check is not None:
        if args.sha256 is None or args.output is not None:
            parser.error("--check requires --sha256 and forbids --output")
    elif args.output is None or args.sha256 is not None:
        parser.error("generation requires --output and forbids --sha256")
    try:
        sources = _source_bytes()
        if args.check is not None:
            raw, digest = _read_artifact(args.check), args.sha256
            record = check_result(raw, digest, sources)
        else:
            path = _explicit_path(args.output)
            record = (_run_live(sources, args.mumei_bin, args.llc_bin, args.cc_bin)
                      if args.live else _record("fixture", sources))
            raw = _canonical(record)
            digest = _digest(raw)
            check_result(raw, digest, sources)
            atomic_write_bytes(path, raw)
        _print_summary(record, digest)
    except (OSError, ValueError, KeyError, TypeError, IndexError, subprocess.TimeoutExpired,
            OverwriteConflict, SymlinkTargetRefused) as exc:
        print(f"benchmark refused: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
