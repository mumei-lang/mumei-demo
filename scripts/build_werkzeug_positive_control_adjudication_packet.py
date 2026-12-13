#!/usr/bin/env python3
"""Build the deterministic Werkzeug human-review packet and empty adjudication template.

Reads only the pinned merged evidence under
``proofs/oss_positive_control_werkzeug_multipart_limit``; never re-runs the audit,
never executes target code, and never manufactures human judgment. Output is
written outside the closed pre-registered artifact root, which is never
modified.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment as ec  # noqa: E402
import werkzeug_positive_control_adjudication as adj  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = Path("proofs/werkzeug_positive_control_adjudication")
PACKET_NAME = "adjudication-packet.v0.json"
TEMPLATE_NAME = "adjudication-template.v0.json"


def write_bytes_once_or_identical(path: Path, payload: bytes) -> str:
    """Fail-closed write: refuse to overwrite different bytes, tolerate identical regeneration.

    Canonical implementation lives in ``evidence_containment``: atomic
    randomized-temp writes that never follow symlinks and never overwrite.
    """
    try:
        return ec.write_bytes_once_or_identical(path, payload)
    except ec.SymlinkTargetRefused as exc:
        raise SystemExit(str(exc)) from None
    except ec.OverwriteConflict as exc:
        raise SystemExit(f"refusing to overwrite differing existing artifact: {path}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=None)
    parser.add_argument("--output-dir", type=Path, default=None)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    evidence_root = args.evidence_root or (REPO_ROOT / adj.EVIDENCE_ROOT)
    output_dir = args.output_dir or (REPO_ROOT / DEFAULT_OUTPUT_DIR)
    containment = adj.output_containment_problems(output_dir, evidence_root)
    if containment:
        raise SystemExit("output containment violation: " + "; ".join(containment))
    try:
        for required in (
            "target_manifest.json",
            "run_manifest.json",
            "triage_verdicts.json",
            "werkzeug_multipart_vulnerable.audit.json",
            "werkzeug_multipart_patched.audit.json",
        ):
            if not (evidence_root / required).is_file():
                raise SystemExit(f"pinned evidence artifact missing: {evidence_root / required}")
            if (evidence_root / required).is_symlink():
                raise SystemExit(f"refusing symlink evidence artifact: {evidence_root / required}")

        packet = adj.build_packet(evidence_root)
        template = adj.build_empty_template(evidence_root)
    except (PermissionError, ValueError, UnicodeDecodeError, KeyError, TypeError) as exc:
        # Pinned-evidence shape/pin failures are controlled operator-visible
        # problems with nothing written — never an uncaught traceback,
        # matching the closeout/validator surfaces.
        print(f"pinned evidence read/validation failure; no packet written: {exc}", file=sys.stderr)
        return 1

    packet_bytes = adj.canonical_bytes(packet)
    template_bytes = adj.canonical_bytes(template)

    packet_path = output_dir / PACKET_NAME
    template_path = output_dir / TEMPLATE_NAME
    packet_state = write_bytes_once_or_identical(packet_path, packet_bytes)
    template_state = write_bytes_once_or_identical(template_path, template_bytes)

    print(
        json.dumps(
            {
                "packet": str(packet_path),
                "packet_state": packet_state,
                "packet_sha256": adj.sha256_bytes(packet_bytes),
                "packet_bytes": len(packet_bytes),
                "template": str(template_path),
                "template_state": template_state,
                "template_sha256": adj.sha256_bytes(template_bytes),
                "template_bytes": len(template_bytes),
                "required_scope_rows": len(packet["scope"]["required_row_ids"]),
                "optional_scope_rows": len(packet["scope"]["optional_row_ids"]),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
