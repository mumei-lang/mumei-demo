"""Collect native link closure reports for the fixed multifile demo cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from evidence_containment import UntrustedSourceRefused, closed_read_bytes

FIXTURES = Path(__file__).resolve().parents[1] / "chain-evidence" / "link-closure"
SCHEMA = "mumei.native-link-closure/v1"
TIMEOUT_SECONDS = 120
REPORT_OUTCOMES = {0: "accepted", 1: "rejected", 3: "inconclusive"}


def _run(binary: Path, work: Path, action: str, *args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            [str(binary), "native-bundle", action, *args],
            cwd=work,
            capture_output=True,
            timeout=TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"native-bundle {action} timed out") from exc
    except OSError as exc:
        raise RuntimeError(f"native-bundle {action} could not start") from exc


def _build(binary: Path, work: Path, source: str, member: str) -> str:
    for name in (source, member):
        shutil.copyfile(FIXTURES / name, work / name)
    result = _run(binary, work, "build", source, "-o", "bundle")
    if result.returncode != 0:
        raise RuntimeError(f"native-bundle build exited with status {result.returncode}")
    try:
        record = closed_read_bytes(work / "bundle" / "native-bundle.json")
    except (OSError, UntrustedSourceRefused) as exc:
        raise RuntimeError("native-bundle build did not produce a readable regular record") from exc
    return hashlib.sha256(record).hexdigest()


def _collect(binary: Path, work: Path, source: str, build_id: str) -> dict:
    result = _run(binary, work, "accept-link", "bundle", source, "--expected-build-id", build_id)
    try:
        report = json.loads(result.stdout)
    except ValueError as exc:
        raise RuntimeError(
            f"native-bundle accept-link produced no valid report (exit {result.returncode})"
        ) from exc
    if not isinstance(report, dict) or report.get("schema_version") != SCHEMA:
        raise RuntimeError("native-bundle accept-link produced an unsupported report")
    if report.get("build_id") != build_id:
        raise RuntimeError("native-bundle accept-link report did not echo the fixture build ID")
    if result.returncode not in REPORT_OUTCOMES or report.get("outcome") != REPORT_OUTCOMES[result.returncode]:
        raise RuntimeError("native-bundle accept-link report does not match the process exit status")
    return {"exit_code": result.returncode, "report": report}


def collect(mumei_bin: Path) -> dict:
    binary = mumei_bin.expanduser().resolve()
    with tempfile.TemporaryDirectory(prefix="link-closure-fixtures-") as tmp:
        # Resolve the owned scratch root, not any files created by the child.
        work = Path(tmp).resolve()
        pure = work / "pure"
        effect = work / "effect"
        pure.mkdir()
        effect.mkdir()

        pure_id = _build(binary, pure, "app.mm", "helpers.mm")
        fresh = _collect(binary, pure, "app.mm", pure_id)
        # Replace the live dependency, not the pinned bundle snapshot.
        (pure / "helpers.mm").unlink()
        shutil.copyfile(FIXTURES / "stale_helpers.mm", pure / "helpers.mm")
        stale = _collect(binary, pure, "app.mm", pure_id)

        effect_id = _build(binary, effect, "effect_app.mm", "effects.mm")
        unprovided = _collect(binary, effect, "effect_app.mm", effect_id)
        return {"fresh": fresh, "stale_dependency": stale, "unprovided_effect": unprovided}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mumei-bin", required=True, type=Path)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cases = collect(args.mumei_bin)
    except OSError:
        print("error: could not prepare link closure fixtures", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(cases, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
