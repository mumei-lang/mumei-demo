"""Standalone scored-sheet provenance verifier (scorer admission layer, PR-1 core).

Answers exactly one question, fail-closed: are these exact scored sheet bytes
the terminal artifact of a sealed I1 human-intake session, and what is the
digest closure of that chain? The sheet is never re-parsed or re-encoded —
byte identity only: the provenance pins the exact bytes the reviewer attested,
so any one-byte difference (even formatting) is unbound.

A ``bound`` verdict is channel attribution and process evidence only — never
proof of humanity, independence, verdict truth, approval, correctness,
adequacy, or production acceptance. This verifier never scores, never
ingests, never captures, never attests, and never executes network, LLM,
measurement, or target code.
"""
from __future__ import annotations

import argparse
import base64
import json
import os
import stat as _stat
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import evidence_containment as ec  # noqa: E402
import human_intake as hi  # noqa: E402

VERDICT_SCHEMA = "mumei-demo.scored-sheet-provenance-verdict/v0"
VERDICT_BOUNDARY = (
    "provenance binding verdict — channel attribution and process evidence only, "
    "never proof of humanity, independence, verdict truth, approval, correctness, "
    "adequacy, or production acceptance"
)

TERMINAL_STATES = ("sealed", "validation_failed", "rejected_ineligible", "quarantined")


def _null_closure() -> dict:
    return {
        "challenge_artifact_sha256": None,
        "provenance_artifact_sha256": None,
        "selected_answer_capture_sha256": None,
        "attestation_capture_artifact_sha256": None,
        "validation_artifact_sha256s": [],
    }


def _verdict(
    verdict: str,
    failure_reason: str,
    sheet_digest: str,
    sheet_byte_count: int,
    closure: dict,
    provenance_obj: dict | None,
    channel_closure,
) -> dict:
    return {
        "schema": VERDICT_SCHEMA,
        "verdict": verdict,
        "failure_reason": failure_reason,
        "sheet_sha256": sheet_digest,
        "sheet_byte_count": sheet_byte_count,
        "session_dir_sha256_closure": closure,
        "intake_session_id": provenance_obj.get("intake_session_id") if provenance_obj else None,
        "workflow": provenance_obj.get("workflow") if provenance_obj else None,
        "sheet_kind": provenance_obj.get("sheet_kind") if provenance_obj else None,
        "review_stage": provenance_obj.get("review_stage") if provenance_obj else None,
        "reviewer_pseudonym": provenance_obj.get("reviewer_pseudonym") if provenance_obj else None,
        "terminal_at_utc": provenance_obj.get("terminal_at_utc") if provenance_obj else None,
        "channel_closure": channel_closure,
        "boundary": VERDICT_BOUNDARY,
    }


def _unbound(reason, sheet_digest, sheet_byte_count, closure=None, provenance_obj=None, channel_closure=None):
    return _verdict("unbound", reason, sheet_digest, sheet_byte_count, closure or _null_closure(), provenance_obj, channel_closure)


def verify_sheet_provenance(
    *,
    sheet_bytes: bytes,
    session_dir: Path,
    channel_evidence: bool = False,
    now=None,
) -> dict:
    """Fail-closed verification. Returns the verdict object (never raises for
    evidence-state problems; operator input errors are the CLI's job)."""
    if now is None:
        now = datetime.now(timezone.utc)
    sheet_digest = hi.sha256_hex(sheet_bytes)
    sheet_byte_count = len(sheet_bytes)
    session_dir = Path(session_dir)

    # ---- step 1: session load with zero-byte contamination closure ----
    if session_dir.is_symlink():
        return _unbound("session-unreadable", sheet_digest, sheet_byte_count)
    if not session_dir.is_dir():
        return _unbound("session-unreadable", sheet_digest, sheet_byte_count)
    session = hi.load_session_artifacts(session_dir)

    # ---- step 2: artifact validity ----
    challenge_entry = session["challenge"]
    if challenge_entry is None or challenge_entry["obj"] is None or challenge_entry["problems"]:
        return _unbound("session-artifact-invalid", sheet_digest, sheet_byte_count)
    provenance_entry = session["provenance"]
    if provenance_entry is None or provenance_entry["obj"] is None or provenance_entry["problems"]:
        return _unbound("session-artifact-invalid", sheet_digest, sheet_byte_count)
    for entry in session["captures"] + session["validations"]:
        if entry["obj"] is None or entry["problems"]:
            return _unbound("session-artifact-invalid", sheet_digest, sheet_byte_count)
    challenge = challenge_entry["obj"]
    provenance = provenance_entry["obj"]

    # identity fields for the verdict are taken from the schema-valid
    # provenance object regardless of the eventual verdict outcome
    prov_identity = provenance

    # ---- step 3: binding consistency ----
    if hi.session_integrity_problems(session, challenge):
        return _unbound("session-binding-inconsistency", sheet_digest, sheet_byte_count, provenance_obj=prov_identity)
    bound_captures, cap_inc = hi.session_bound_captures(session, challenge)
    bound_validations, val_inc = hi.session_bound_validations(session, challenge)
    if cap_inc or val_inc:
        return _unbound("session-binding-inconsistency", sheet_digest, sheet_byte_count, provenance_obj=prov_identity)

    # provenance identity binding to the pinned challenge: the verdict carries
    # these fields as attribution evidence, so silent divergence from the
    # challenge bytes is a binding inconsistency, never a cosmetic one
    for key in ("intake_session_id", "workflow", "sheet_kind", "review_stage", "reviewer_pseudonym", "cohort_binding_sha256"):
        if provenance.get(key) != challenge.get(key):
            return _unbound("session-binding-inconsistency", sheet_digest, sheet_byte_count, provenance_obj=prov_identity)

    # ---- step 4: terminal composition ----
    state = provenance["terminal_state"]
    if state != "sealed":
        reason = f"terminal-not-sealed:{state}" if state in TERMINAL_STATES else "terminal-not-sealed:unknown"
        return _unbound(reason, sheet_digest, sheet_byte_count, provenance_obj=prov_identity)

    closure = {
        "challenge_artifact_sha256": provenance["challenge_artifact_sha256"],
        "provenance_artifact_sha256": provenance_entry["sha256"],
        "selected_answer_capture_sha256": provenance["selected_answer_capture_sha256"],
        "attestation_capture_artifact_sha256": provenance["attestation_capture_artifact_sha256"],
        "validation_artifact_sha256s": list(provenance["validation_artifact_sha256s"]),
    }

    # ---- step 5/6: sheet byte identity + chain integrity ----
    if sheet_digest != provenance["canonical_sheet_sha256"]:
        return _unbound("sheet-bytes-mismatch", sheet_digest, sheet_byte_count, closure, prov_identity)
    if sheet_byte_count != provenance["canonical_sheet_byte_count"]:
        return _unbound("sheet-byte-count-mismatch", sheet_digest, sheet_byte_count, closure, prov_identity)

    if provenance["challenge_artifact_sha256"] != challenge_entry["sha256"]:
        return _unbound("chain-digest-mismatch:challenge", sheet_digest, sheet_byte_count, closure, prov_identity)

    capture_by_digest = {entry["sha256"]: entry for entry in bound_captures}
    validation_by_digest = {entry["sha256"]: entry for entry in bound_validations}

    # exact ordered list equality with the actual bound artifacts, mirroring
    # the I1 terminal consistency requirement: ascending capture_index order
    # for answer captures, ascending validation_index order for validations.
    # subset membership is insufficient — a reordered digest list is tampered
    # provenance even when the multiset matches, and an unreferenced extra
    # bound artifact is a quarantine-required inconsistency, never admissible
    actual_answer_digests = [
        entry["sha256"]
        for entry in sorted(
            (entry for entry in bound_captures if entry["obj"]["purpose"] == "judgment-answer"),
            key=lambda e: e["obj"]["capture_index"],
        )
    ]
    if provenance["answer_capture_artifact_sha256s"] != actual_answer_digests:
        return _unbound("chain-digest-mismatch:capture", sheet_digest, sheet_byte_count, closure, prov_identity)
    actual_validation_digests = [
        entry["sha256"]
        for entry in sorted(bound_validations, key=lambda e: e["obj"]["validation_index"])
    ]
    if provenance["validation_artifact_sha256s"] != actual_validation_digests:
        return _unbound("chain-digest-mismatch:validation", sheet_digest, sheet_byte_count, closure, prov_identity)
    actual_attestation_digests = [
        entry["sha256"] for entry in bound_captures if entry["obj"]["purpose"] == "attestation"
    ]
    if len(actual_attestation_digests) != 1:
        return _unbound("chain-digest-mismatch:attestation", sheet_digest, sheet_byte_count, closure, prov_identity)
    if provenance["attestation_capture_artifact_sha256"] != actual_attestation_digests[0]:
        return _unbound("chain-digest-mismatch:attestation", sheet_digest, sheet_byte_count, closure, prov_identity)

    selected = capture_by_digest.get(provenance["selected_answer_capture_sha256"])
    if selected is None or selected["obj"].get("purpose") != "judgment-answer":
        return _unbound("chain-digest-mismatch:capture", sheet_digest, sheet_byte_count, closure, prov_identity)
    if provenance["selected_answer_capture_sha256"] not in provenance["answer_capture_artifact_sha256s"]:
        return _unbound("chain-digest-mismatch:capture", sheet_digest, sheet_byte_count, closure, prov_identity)

    # loop closure: the selected capture's raw bytes must be exactly the sheet bytes
    selected_raw = base64.b64decode(selected["obj"]["raw_content_base64"], validate=True)
    if selected_raw != sheet_bytes:
        return _unbound("chain-digest-mismatch:capture", sheet_digest, sheet_byte_count, closure, prov_identity)

    # at least one valid, clean validation artifact over exactly these sheet bytes
    sheet_validations = [
        entry for digest in provenance["validation_artifact_sha256s"]
        for entry in [validation_by_digest[digest]]
        if entry["obj"].get("outcome") == "valid"
        and entry["obj"].get("problems") == []
        and entry["obj"].get("subject_kind") == "canonical-sheet"
        and entry["obj"].get("subject_sha256") == sheet_digest
    ]
    if not sheet_validations:
        return _unbound("chain-digest-mismatch:validation", sheet_digest, sheet_byte_count, closure, prov_identity)

    # ---- step 7: attestation binding ----
    att_entry = capture_by_digest.get(provenance["attestation_capture_artifact_sha256"])
    if att_entry is None or att_entry["obj"].get("purpose") != "attestation":
        return _unbound("chain-digest-mismatch:attestation", sheet_digest, sheet_byte_count, closure, prov_identity)
    att_obj = att_entry["obj"]
    att_raw = base64.b64decode(att_obj["raw_content_base64"], validate=True)
    try:
        attestation = hi.strict_json_bytes(att_raw)
    except (ValueError, json.JSONDecodeError):
        return _unbound("attestation-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
    if hi.validate_attestation_object(attestation):
        return _unbound("attestation-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
    if attestation["canonical_sheet_sha256"] != sheet_digest:
        return _unbound("attestation-sheet-mismatch", sheet_digest, sheet_byte_count, closure, prov_identity)
    att_validations = hi.attestation_validation_entries(attestation, sheet_validations)
    if not att_validations:
        return _unbound("chain-digest-mismatch:validation", sheet_digest, sheet_byte_count, closure, prov_identity)
    if (
        attestation["challenge_nonce"] != challenge["challenge_nonce"]
        or attestation["reviewer_pseudonym"] != challenge["reviewer_pseudonym"]
        or att_obj["challenge_nonce"] != challenge["challenge_nonce"]
        or att_obj["channel_actor"]["claimed_reviewer_pseudonym"] != challenge["reviewer_pseudonym"]
    ):
        return _unbound("attestation-identity-mismatch", sheet_digest, sheet_byte_count, closure, prov_identity)

    # V1 attests only its exact validation; later reports remain in the seal's history.
    att_captured = hi.parse_strict_timestamp(att_obj["captured_at_utc"])
    issued = hi.parse_strict_timestamp(challenge["issued_at_utc"])
    terminal_at = hi.parse_strict_timestamp(provenance["terminal_at_utc"])
    validation_times = [
        hi.parse_strict_timestamp(entry["obj"]["validated_at_utc"]) for entry in sheet_validations
    ]
    if att_captured is None or issued is None or terminal_at is None or any(t is None for t in validation_times):
        return _unbound("session-artifact-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
    latest_attested_validation = max(
        hi.parse_strict_timestamp(entry["obj"]["validated_at_utc"]) for entry in att_validations
    )
    if att_captured < issued or att_captured < latest_attested_validation:
        return _unbound("chain-digest-mismatch:validation", sheet_digest, sheet_byte_count, closure, prov_identity)
    if terminal_at < att_captured or terminal_at < max(validation_times):
        return _unbound("chain-digest-mismatch:validation", sheet_digest, sheet_byte_count, closure, prov_identity)

    # ---- step 8: optional channel closure ----
    channel_closure = None
    if channel_evidence:
        import human_intake_channel as hic  # noqa: E402

        scan = hic.scan_channel_artifacts(
            session_dir,
            challenge=challenge,
            now=now,
            captures=bound_captures,
        )
        if scan["problems"]:
            return _unbound("channel-link-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
        link_digests = []
        for entry in scan["links"]:
            if entry["obj"] is None or entry["problems"]:
                return _unbound("channel-link-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
            link_digests.append(entry["sha256"])
        evidence_digests = []
        for entry in scan["evidence"]:
            if entry["obj"] is None or entry["problems"]:
                return _unbound("channel-link-invalid", sheet_digest, sheet_byte_count, closure, prov_identity)
            evidence_digests.append(entry["sha256"])
        selected_links = [
            entry["sha256"] for entry in scan["links"]
            if entry["obj"]["capture_artifact_sha256"] == provenance["selected_answer_capture_sha256"]
        ]
        channel_closure = {
            "channel_evidence_sha256s": sorted(evidence_digests),
            "channel_capture_link_sha256s": sorted(link_digests),
            "selected_capture_link_sha256s": sorted(selected_links),
        }

    return _verdict("bound", "", sheet_digest, sheet_byte_count, closure, prov_identity, channel_closure)


def verdict_canonical_bytes(verdict: dict) -> bytes:
    return hi.canonical_bytes(verdict)


def _error(reason: str) -> int:
    print(json.dumps({"status": "error", "reason": reason}, sort_keys=True, separators=(",", ":")))
    return 2


def _read_sheet_bytes(path_str: str):
    """Operator-input sheet read with the same zero-byte contamination closure
    as session artifacts: symlink never followed, nonregular never opened,
    symlinked parent refused. Returns (bytes, error_reason)."""
    path = Path(path_str)
    if path.is_symlink():
        return None, "sheet file is a symlink — never followed"
    for parent in (path.parent, *path.parent.parents):
        if parent.is_symlink():
            return None, "sheet file parent component is a symlink"
    try:
        mode = os.lstat(path).st_mode
    except OSError:
        return None, "sheet file unreadable"
    if not _stat.S_ISREG(mode):
        return None, "sheet file is not a regular file — never opened"
    try:
        return path.read_bytes(), None
    except OSError:
        return None, "sheet file unreadable"


def cmd_verify(args) -> int:
    sheet_bytes, error = _read_sheet_bytes(args.sheet_file)
    if error:
        return _error(error)
    now = datetime.now(timezone.utc)
    verdict = verify_sheet_provenance(
        sheet_bytes=sheet_bytes,
        session_dir=Path(args.session_dir),
        channel_evidence=args.channel_evidence,
        now=now,
    )
    artifact = verdict_canonical_bytes(verdict)
    if args.out:
        try:
            ec.write_bytes_once_or_identical(Path(args.out), artifact, private=True)
        except (ec.SymlinkTargetRefused, ec.OverwriteConflict, OSError):
            return _error("verdict artifact write failed fail-closed")
    else:
        sys.stdout.buffer.write(artifact)
    return 0 if verdict["verdict"] == "bound" else 1


def build_parser():
    parser = argparse.ArgumentParser(description="scored-sheet provenance verifier (PR-1 core)")
    sub = parser.add_subparsers(dest="command", required=True)
    verify = sub.add_parser("verify")
    verify.add_argument("--sheet-file", required=True)
    verify.add_argument("--session-dir", required=True)
    verify.add_argument("--channel-evidence", action="store_true")
    verify.add_argument("--out", default=None)
    verify.set_defaults(func=cmd_verify)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
