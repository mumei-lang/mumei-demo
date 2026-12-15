"""Verify a demo source after proving its std import through Core."""

import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory


def verify_with_std_proof(module: str, verify_args: list[str]) -> int:
    binary = os.environ["MUMEI_BIN"]
    bundler = Path(os.environ["MUMEI_REPO"]) / "scripts" / "bundle_std_certs.py"
    env = os.environ.copy()
    env.pop("MUMEI_PROOF_BUNDLE", None)
    with TemporaryDirectory(prefix="mumei-std-proof-") as directory:
        work = Path(directory)
        certs = work / "certs"
        certs.mkdir()
        source = Path(env["MUMEI_STD_PATH"]) / f"{module}.mm"
        cert = certs / f"{source.stem}.proof.json"
        proof = subprocess.run(
            [binary, "verify", str(source), "--json", "--proof-cert", "--output",
             str(cert), "--report-dir", str(work)],
            env=env, capture_output=True, text=True, check=False,
        )
        if proof.returncode or not cert.is_file():
            sys.stderr.write(f"Could not generate an import proof for {source.name}\n")
            sys.stderr.write(proof.stdout + proof.stderr)
            return proof.returncode or 1

        bundle = work / "std-proof-bundle.json"
        pack = subprocess.run(
            [sys.executable, str(bundler), "--certs-dir", str(certs), "--output", str(bundle)],
            capture_output=True, text=True, check=False,
        )
        if pack.returncode or not bundle.is_file():
            sys.stderr.write(f"Could not bundle the import proof for {source.name}\n")
            sys.stderr.write(pack.stdout + pack.stderr)
            return pack.returncode or 1

        env["MUMEI_PROOF_BUNDLE"] = str(bundle)
        return subprocess.run([binary, "verify", *verify_args], env=env, check=False).returncode


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(f"usage: {sys.argv[0]} MODULE SOURCE [VERIFY_ARGS ...]")
    sys.exit(verify_with_std_proof(sys.argv[1], sys.argv[2:]))
