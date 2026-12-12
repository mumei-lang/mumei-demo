#!/usr/bin/env python3
"""Machine-TV instruction-stream pilot artifact generator (small scope).

Produces the first producer-side `machine-tv-instruction-stream/v0` artifact:
a byte-level instruction-stream recording over a real object file compiled
from a verified .mm source through the pinned mumei toolchain
(.mm -> llvm-ir -> object -> objdump decode).

Honest scope: byte-level objdump transcription only. Never translation
correctness, hardware equivalence, semantic equivalence, ISA correctness of
the comparison, adequacy, approval, or defect absence. The artifact exists so
consumer interface validation (consumer-pilot #276) can move off
not_established: digests recompute, byte windows reconstruct, decode outcomes
are closed-vocabulary.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_containment as ec  # noqa: E402

SCHEMA = "machine-tv-instruction-stream/v0"
BOUNDARY = (
    "byte-level objdump transcription of a real compiled object only — never translation "
    "correctness, hardware equivalence, semantic equivalence, ISA correctness, adequacy, "
    "approval, defect absence, build provenance beyond the recorded toolchain identity, or "
    "outcome-quality evidence. comparison against any model is outside scope here and belongs "
    "to the consumer's independent validation"
)

INSTR_RE = re.compile(r"^\s*([0-9a-f]+):\t((?:[0-9a-f]{2} )+)\s+\t?(\S+)(?:\s+(.*))?$")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    result = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if result.returncode != 0:
        raise SystemExit(f"toolchain step failed ({cmd[0]}): {result.stderr.strip()[:200]}")
    return result


def parse_objdump(text: str) -> tuple[list[dict], list[str]]:
    instructions: list[dict] = []
    failures: list[str] = []
    for line in text.splitlines():
        m = INSTR_RE.match(line)
        if not m:
            continue
        offset_hex, bytes_field, mnemonic, operands = m.groups()
        byte_tokens = bytes_field.split()
        entry = {
            "offset": int(offset_hex, 16),
            "byte_count": len(byte_tokens),
            "bytes_hex": "".join(byte_tokens),
            "mnemonic": mnemonic,
            "operands_text": (operands or "").strip(),
        }
        if mnemonic.startswith("(bad") or mnemonic == ".byte":
            failures.append(f"offset {entry['offset']}: undecodable bytes {entry['bytes_hex']} — recorded, never silently dropped")
            entry["mnemonic"] = "decode_failure"
        instructions.append(entry)
    return instructions, failures


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", type=Path, required=True, help="verified .mm source")
    parser.add_argument("--mumei-bin", type=Path, required=True)
    parser.add_argument("--llc", type=Path, default=None, help="llc binary; default /usr/lib/llvm-17/bin/llc")
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.llc is None:
        args.llc = Path("/usr/lib/llvm-17/bin/llc")

    env = dict(os.environ, LLVM_SYS_170_PREFIX=os.environ.get("LLVM_SYS_170_PREFIX", "/usr/lib/llvm-17"))
    with tempfile.TemporaryDirectory() as td:
        work = Path(td)
        src = work / args.source.name
        src.write_bytes(args.source.read_bytes())
        run([str(args.mumei_bin), "build", str(src), "--emit", "llvm-ir"], cwd=work, env=env)
        ir_files = sorted(work.glob("*.ll"))
        if not ir_files:
            raise SystemExit("no llvm-ir emitted — verification must pass before any object exists")
        obj = work / "pilot.o"
        run([str(args.llc), "-filetype=obj", str(ir_files[0]), "-o", str(obj)])
        obj_bytes = obj.read_bytes()
        disassembly = run(["objdump", "-d", str(obj)]).stdout

    instructions, failures = parse_objdump(disassembly)
    if not instructions:
        raise SystemExit("no instructions decoded — empty stream is never a valid pilot artifact")
    total_bytes = sum(i["byte_count"] for i in instructions)
    object_digest = sha256_bytes(obj_bytes)
    # content-addressed object bytes: consumers recompute the digest from the
    # committed bytes and never need producer cooperation or re-execution
    objects_dir = args.output.parent / "objects"
    object_path = objects_dir / f"{object_digest}.o"
    # Content-addressed immutable object bytes: identical regeneration is
    # accepted as identical; differing bytes at the same content-addressed
    # path are a hard conflict; symlink targets/parents are refused even
    # when the victim bytes are byte-identical.
    ec.write_bytes_once_or_identical(object_path, obj_bytes)
    object_ref = f"objects/{object_digest}.o"
    artifact = {
        "schema": SCHEMA,
        "version": "pilot-2",
        "object_digest": object_digest,
        "byte_window": {
            "section": ".text",
            "start_offset": 0,
            "byte_count": total_bytes,
            "encoding": "x86-64 machine code, objdump decimal-offset transcription",
        },
        "isa_profile": "x86-64 scalar subset — lifter-deferred areas (x87/mxcsr/i128/loops/calls) absent by construction of the pilot source",
        "instructions": instructions,
        "outside_profile_reasons": failures,
        "symbol_identity": {
            "function": args.source.stem,
            "toolchain": "mumei build --emit llvm-ir + llc -filetype=obj + objdump -d",
            "object_artifact": object_ref,
        },
        "boundary": BOUNDARY,
    }
    # Regenerable operator-target artifact JSON: atomic replacement;
    # symlink/nonregular targets and symlinked parents refused.
    encoded = json.dumps(artifact, indent=2) + "\n"
    ec.atomic_replace_bytes(args.output, encoded.encode("utf-8"))
    print(f"instruction-stream pilot: {len(instructions)} instructions, {total_bytes} bytes, object {artifact['object_digest'][:16]}... -> {args.output}; object bytes -> {object_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
