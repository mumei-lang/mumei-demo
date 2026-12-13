#!/usr/bin/env python3
"""Build the deterministic closeout status report for the Werkzeug positive-control cohort.

The report is a recomputation over pinned bytes only. The detection endpoint is
re-read from the pinned machine evidence and can never advance without valid
independent human adjudication; with no valid adjudication artifact the
adjudication state is reported as ``pending_independent_human``. This builder
never modifies the pinned evidence and never manufactures human judgment.

Opt-in strict provenance binding (``--sheet-provenance DIR``): the supplied
adjudication artifact bytes must be the exact terminal sheet bytes of a sealed
I1 human-intake session rooted at DIR, verified byte-for-byte before any report
is written. An unbound sheet exits nonzero with no report written or modified.
A bound verdict is channel attribution and process evidence only — never proof
of humanity, independence, verdict truth, correctness, adequacy, or production
acceptance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import evidence_containment as ec  # noqa: E402
import scored_sheet_execution as execution  # noqa: E402
import verify_scored_sheet_provenance as sheet_provenance  # noqa: E402
import werkzeug_positive_control_adjudication as adj  # noqa: E402
from positive_control_adjudication_common import InputPermissionError  # noqa: E402
from build_werkzeug_positive_control_adjudication_packet import PACKET_NAME, TEMPLATE_NAME  # noqa: E402
from validate_werkzeug_positive_control_adjudication import validate  # noqa: E402

DEFAULT_OUTPUT = Path("docs/analysis/2026-12-13-werkzeug-positive-control-closeout.md")
DEFAULT_PACKET_DIR = Path("proofs/werkzeug_positive_control_adjudication")
EXECUTION_REPORT = "docs/analysis/2026-12-12-werkzeug-positive-control-execution.md"
PREREGISTRATION = "docs/analysis/2026-12-12-werkzeug-positive-control-preregistration.md"
AMENDMENT = "docs/analysis/2026-12-13-werkzeug-positive-control-adjudication-amendment.md"

PROVENANCE_BINDING_BOUNDARY = sheet_provenance.VERDICT_BOUNDARY


def pin_row(rel: str, path: Path) -> str:
    raw = adj.read_pinned_input_bytes(path)
    return f"| `{rel}` | {len(raw)} | `{adj.sha256_bytes(raw)}` |"


def pin_row_bytes(rel: str, raw: bytes) -> str:
    return f"| `{rel}` | {len(raw)} | `{adj.sha256_bytes(raw)}` |"


STATUS_BY_ADJUDICATION_STATE = {
    "pending_independent_human": (
        "machine-surface measurement closed out as pinned; independent human adjudication pending"
    ),
    "partial": (
        "machine-surface measurement closed out as pinned; independent human adjudication partial "
        "(schema/binding validity is procedural only; no verdict is established truth)"
    ),
    "complete": (
        "machine-surface measurement closed out as pinned; independent human adjudication complete "
        "(schema/binding validity is procedural only; no verdict is established truth)"
    ),
}


def status_line(adjudication_state: str) -> str:
    """Header status derived from the same adjudication state the endpoint table shows.

    The header must never contradict the table; unknown states fail closed
    rather than produce a mismatched report.
    """
    try:
        return STATUS_BY_ADJUDICATION_STATE[adjudication_state]
    except KeyError:
        raise SystemExit(f"unknown adjudication state for status derivation: {adjudication_state!r}") from None


def verify_strict_provenance(sheet_bytes: bytes, session_dir: Path) -> dict:
    """Byte-exact provenance binding verdict for the adjudication sheet.

    The exact bytes of the adjudication artifact — never a re-encoding — must
    be the terminal sheet bytes of the sealed I1 session. Any one-byte
    difference is unbound. The caller passes the read-once sheet bytes so the
    same byte string is bound, validated, scored, and digest-pinned (no
    verification/scoring read-split on the mutable path).
    """
    return sheet_provenance.verify_sheet_provenance(sheet_bytes=sheet_bytes, session_dir=session_dir)


def sheet_read_problems(adjudication_path: Path) -> list[str]:
    try:
        return adj.pinned_input_read_problems(adjudication_path)
    except PermissionError as exc:
        raise SystemExit(f"adjudication sheet unreadable: {adjudication_path}: {exc}") from None


def read_sheet_bytes_once(adjudication_path: Path) -> bytes:
    """The single read of the adjudication sheet bytes for one closeout
    invocation — containment-closed (symlink components and non-regular
    targets rejected before opening) and controlled (no uncaught tracebacks).
    Every consumer — provenance binding, validation, completeness scoring,
    and digest pinning — must use these exact bytes."""
    problems = sheet_read_problems(adjudication_path)
    if problems:
        raise SystemExit(f"adjudication sheet containment violation: {'; '.join(problems)}") from None
    try:
        return adjudication_path.read_bytes()
    except OSError as exc:
        raise SystemExit(f"adjudication sheet unreadable: {adjudication_path}: {exc}") from None


def build_closeout(
    repo_root: Path,
    evidence_root: Path,
    packet_dir: Path,
    adjudication_path: Path | None,
    provenance_verdict: dict | None = None,
    strict_mode: bool = False,
    adjudication_bytes: bytes | None = None,
    *,
    bound: execution.BoundExecution | None = None,
) -> str:
    if bound is not None:
        adjudication_bytes = bound.sheets[0].raw
        provenance_verdict = bound.sheets[0].verdict
        strict_mode = True
    triage_path = evidence_root / "triage_verdicts.json"
    try:
        triage = adj.strict_load_pinned(triage_path)
        triage_shape = adj.triage_shape_problems(triage)
        if triage_shape:
            raise ValueError("pinned triage verdicts shape invalid: " + "; ".join(triage_shape[:5]))
        if not isinstance(triage.get("positive_control_detection_state"), str):
            raise ValueError("pinned triage verdicts positive_control_detection_state is not a string")
        detection_state = triage["positive_control_detection_state"]
        packet_rows = adj.derive_packet_rows(evidence_root)
    except (ValueError, UnicodeDecodeError, KeyError, TypeError) as exc:
        # Pinned machine-evidence reads are containment-closed strict JSON:
        # a symlinked, non-regular, malformed, or pin-diverging artifact is a
        # controlled failure with no report — never an uncaught traceback and
        # never victim bytes silently scored as evidence.
        raise SystemExit(f"pinned evidence read/parse failure; no report written: {exc}") from None
    required = [row for row in packet_rows if row["adjudication_scope"] == "required"]
    optional = [row for row in packet_rows if row["adjudication_scope"] == "optional"]
    candidates = [row for row in packet_rows if row["candidate_match"]]

    packet_path = packet_dir / PACKET_NAME
    template_path = packet_dir / TEMPLATE_NAME

    adjudication_state = "pending_independent_human"
    adjudication_note = (
        "No valid adjudication artifact with non-pending decisions was supplied; "
        "the pre-registered independent human adjudication has not been performed"
    )
    if adjudication_path is not None:
        if adjudication_bytes is None and not sheet_read_problems(adjudication_path):
            # Direct library callers get the same read-once closure the CLI
            # enforces: one controlled read whose bytes drive validation,
            # completeness scoring, and digest pinning. Sheets failing the
            # containment closure stay unread here so the validator reports
            # its controlled invalid outcome for symlink/absent inputs.
            adjudication_bytes = read_sheet_bytes_once(adjudication_path)
        try:
            result = validate(
                adjudication_path, evidence_root, sheet_bytes=adjudication_bytes, fail_on_permission_error=True
            )
        except (PermissionError, InputPermissionError) as exc:
            raise SystemExit(f"input read failure; no report written: {exc}") from None
        if result["outcome"] != "valid":
            if bound is not None:
                raise execution.ExecutionBindingError("plan sheet is invalid for Werkzeug scoring")
            adjudication_note = (
                f"Supplied adjudication artifact `{adjudication_path}` is invalid and is not scored: "
                + "; ".join(result["problems"][:5])
            )
        elif adjudication_bytes is None:
            raise SystemExit(
                "adjudication sheet byte-identity invariant violated: valid sheet without read-once bytes; "
                "no report written"
            )
        else:
            # The exact read-once bytes — never a re-read of the mutable path —
            # drive completeness scoring, so the bytes whose decisions determine
            # the reported state are the same bytes that were provenance-bound.
            doc = adj.strict_loads(adjudication_bytes)
            completeness = adj.adjudication_completeness(doc, packet_rows)
            if completeness == "pending_independent_human":
                adjudication_note = "The supplied adjudication artifact is valid but carries no non-pending decisions"
            else:
                adjudication_state = completeness
                adjudication_note = (
                    "The supplied adjudication artifact is schema/binding valid; validity is procedural only and "
                    "this report does not treat any verdict as established truth"
                )

    if strict_mode:
        verdict_digest = hashlib.sha256(sheet_provenance.verdict_canonical_bytes(provenance_verdict)).hexdigest()
        binding_section = f"""## 3. Strict provenance binding (opt-in)

This report was built in strict provenance-binding mode: the supplied
adjudication artifact bytes were verified byte-for-byte as the exact terminal
sheet of a sealed I1 human-intake session before this report was written. An
unbound sheet would have exited nonzero with no report written or modified.

| surface | value |
|---|---|
| binding mode | `strict` |
| verdict | `{provenance_verdict["verdict"]}` |
| verdict artifact sha256 | `{verdict_digest}` |
| intake session id | `{provenance_verdict.get("intake_session_id")}` |
| sheet byte count | {provenance_verdict.get("sheet_byte_count")} |
| boundary | {PROVENANCE_BINDING_BOUNDARY} |

The binding is byte identity only: the provenance chain pins the exact bytes
the reviewer attested, and this report never re-parses or re-encodes the sheet
for binding purposes. The verdict is channel attribution and process evidence
only — it is never proof of humanity, independence, verdict truth, approval,
correctness, adequacy, or production acceptance, and no verdict is promoted to
`auto_provisional` or production acceptance by this binding.
"""
    else:
        binding_section = """## 3. Provenance binding state

This report was built in default mode: **no provenance binding check was
performed**. The adjudication artifact, when supplied, is validated for
schema/binding shape only; whether its bytes are the terminal artifact of a
sealed I1 human-intake session is `not_established` in this mode. Strict mode
(`--sheet-provenance`) binds the exact sheet bytes against a sealed session
verify-first and writes no report when unbound.
"""

    if bound is not None:
        binding_section += bound.markdown()

    pins = []
    pin_inputs = [
        ("target_manifest.json", evidence_root / "target_manifest.json"),
        ("run_manifest.json", evidence_root / "run_manifest.json"),
        ("triage_verdicts.json", triage_path),
        ("werkzeug_multipart_vulnerable.audit.json", evidence_root / "werkzeug_multipart_vulnerable.audit.json"),
        ("werkzeug_multipart_patched.audit.json", evidence_root / "werkzeug_multipart_patched.audit.json"),
        ("inputs/vulnerable/werkzeug/sansio/multipart.py", evidence_root / "inputs/vulnerable/werkzeug/sansio/multipart.py"),
        ("inputs/vulnerable/werkzeug/formparser.py", evidence_root / "inputs/vulnerable/werkzeug/formparser.py"),
        ("inputs/patched/werkzeug/sansio/multipart.py", evidence_root / "inputs/patched/werkzeug/sansio/multipart.py"),
        ("inputs/patched/werkzeug/formparser.py", evidence_root / "inputs/patched/werkzeug/formparser.py"),
    ]
    try:
        for rel, path in pin_inputs:
            pins.append(pin_row(f"proofs/oss_positive_control_werkzeug_multipart_limit/{rel}", path))
        for path, name in ((packet_path, PACKET_NAME), (template_path, TEMPLATE_NAME)):
            if not path.is_file():
                raise SystemExit(f"generated artifact missing; run the packet builder first: {path}")
            pins.append(pin_row(f"proofs/werkzeug_positive_control_adjudication/{name}", path))
    except (PermissionError, ValueError) as exc:
        raise SystemExit(f"pinned evidence containment violation; no report written: {exc}") from None
    if adjudication_bytes is not None:
        # The raw adjudication sheet bytes this report derives the adjudication
        # state from are pinned exactly as consumed (read-once closure), in
        # every mode — a consumer can re-verify which sheet bytes produced the
        # reported state without producer cooperation.
        pins.append(pin_row_bytes(f"supplied adjudication sheet ({adjudication_path})", adjudication_bytes))

    pin_table = "\n".join(pins)

    vulnerable_required = sum(1 for row in required if row["run_side"] == "vulnerable")
    patched_required = sum(1 for row in required if row["run_side"] == "patched")

    header_status = status_line(adjudication_state)

    text = f"""# Werkzeug positive-control closeout status (2026-12-13)

- **Status:** {header_status}
- **Cohort:** `werkzeug-multipart-limit-positive-control-2026-12-12`
- **Pre-registration:** `{PREREGISTRATION}` (adjudication-artifact migration transparently amended before adjudication: `{AMENDMENT}`)
- **Execution report:** `{EXECUTION_REPORT}`
- **Evidence boundary:** {adj.CLOSEOUT_BOUNDARY}

## 1. Endpoints

| endpoint | state |
|---|---|
| positive-control detection state | `{detection_state}` |
| adjudication state | `{adjudication_state}` |

{adjudication_note}.

The detection endpoint is read from the pinned machine evidence. Because this
cohort contains zero pre-registered machine candidates and the vulnerable-run
per-function verification surface carries `unverifiable` statuses with 12
`unsupported_or_inconclusive` vulnerable-run rows, no adjudication outcome can
convert the endpoint to `confirmed_detected` or to
`missed_no_machine_candidate`: `inconclusive_environment_or_extraction` is the
final machine-surface state for this pinned control. It is not a
machine-surface miss and not a detection. Human adjudication can still advance
only the per-finding classifications and the patched-run noise endpoint within
the pre-registered taxonomy. No confirmed detection, no confirmed miss, no
defect truth, no exploitability, and no production acceptance is established
or claimed here.

## 2. Adjudication packet machinery

The reviewer packet and empty adjudication template are deterministic products
of the pinned evidence, generated outside the closed pre-registered artifact
root, which is never modified. Because pre-registration section 7 named
`triage_verdicts.json` the adjudication artifact while section 8 void rule 7
forbids overwriting any pinned artifact after inspection, the adjudication
record is migrated to the separate post-adjudication schema by transparent
pre-adjudication amendment
(`{AMENDMENT}`); the row-shape differences and the rationale-vacuity rule
change are documented there exactly:

```bash
python3 scripts/build_werkzeug_positive_control_adjudication_packet.py
python3 scripts/validate_werkzeug_positive_control_adjudication.py proofs/werkzeug_positive_control_adjudication/adjudication-template.v0.json
python3 scripts/build_werkzeug_positive_control_closeout_report.py --check
```

| surface | count |
|---|---:|
| machine finding rows total | {len(packet_rows)} |
| pre-registered positive-control candidates | {len(candidates)} |
| required adjudication scope rows | {len(required)} (vulnerable {vulnerable_required}, patched {patched_required}) |
| optional adjudication scope rows | {len(optional)} |

Required scope covers the rows the endpoints cannot advance without:
unadjudicated machine findings and any positive-control candidates. Optional
scope rows are deterministic operational classifications
(`unsupported_or_inconclusive`, `environment_or_budget_failure`); reviewing
them is permitted but never required, and their bucket is not a truth claim.
The packet does not present every finding as requiring human judgment.

The empty template carries `adjudicator: null`, every decision `pending`, and
empty rationale/source lines. It manufactures no verdict. The validator is
strict fail-closed: duplicate-key and non-finite JSON rejection, exact key
sets, the pre-registered decision vocabulary, per-row fingerprint binding to
the pinned audit findings, automated-identity adjudicator rejection,
independence declarations, timestamps, source-line-tied rationale for decided
rows, and machine/human artifact separation. An invalid or incomplete verdict
sheet is not scored, matching the pre-registration as transparently amended
before adjudication (the adjudication record lives in a separate
post-adjudication artifact; the closed execution root is never modified).

{binding_section}

## 4. Digest pins

Every generated artifact and every pinned input this report derives from:

| artifact | bytes | sha256 |
|---|---:|---|
{pin_table}

## 5. Non-establishment boundaries

This closeout does not establish or claim:

- confirmed detection or confirmed miss of the positive-control signature;
- defect truth or falsity of any machine finding;
- exploitability of any deployment, CVSS severity correctness, or universal
  Werkzeug security;
- correctness, adequacy, semantic equivalence, or production acceptance;
- a complete noise surface (the patched-run operational surface is incomplete
  because per-function verification carries `unverifiable` statuses);
- any change to the historical execution record or its pins, which are immutable.
"""
    return text


REPO_ROOT = Path(__file__).resolve().parents[1]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence-root", type=Path, default=None)
    parser.add_argument("--packet-dir", type=Path, default=None)
    parser.add_argument("--adjudication", type=Path, default=None)
    parser.add_argument(
        "--sheet-provenance",
        type=Path,
        default=None,
        metavar="DIR",
        help="Opt-in strict provenance binding: the --adjudication sheet bytes must be the exact "
        "terminal sheet bytes of the sealed I1 session rooted at DIR. Verify-first: an unbound "
        "sheet exits nonzero with no report written or modified. Requires --adjudication.",
    )
    parser.add_argument("--output", type=Path, default=None)
    execution.add_arguments(parser)
    parser.add_argument("--check", action="store_true", help="verify the committed report matches regeneration without writing")
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    evidence_root = args.evidence_root or (REPO_ROOT / adj.EVIDENCE_ROOT)
    packet_dir = args.packet_dir or (REPO_ROOT / DEFAULT_PACKET_DIR)
    try:
        bound = execution.prepare(
            args, "werkzeug-positive-control", [args.adjudication] if args.adjudication is not None else [],
        )
    except execution.ExecutionBindingError as exc:
        return execution.refuse(str(exc))
    output = bound.output if bound is not None else (args.output or (REPO_ROOT / DEFAULT_OUTPUT))
    containment = adj.output_containment_problems(output, evidence_root)
    if containment:
        if bound is not None:
            return execution.refuse("; ".join(containment))
        raise SystemExit("output containment violation: " + "; ".join(containment))

    strict_mode = args.sheet_provenance is not None
    provenance_verdict = None
    sheet_bytes: bytes | None = None
    sheet_containment: list[str] = []
    if args.adjudication is not None and bound is None:
        sheet_containment = sheet_read_problems(args.adjudication)
        if not sheet_containment:
            # The single read of the sheet for this invocation: provenance
            # binding, validation, completeness scoring, and digest pinning all
            # consume exactly these bytes — the byte-identity invariant holds
            # by construction, with no verification/scoring read-split.
            sheet_bytes = read_sheet_bytes_once(args.adjudication)
    if strict_mode:
        if args.adjudication is None:
            print("Error: --sheet-provenance requires --adjudication", file=sys.stderr)
            return 1
        # verify-first: binding failure writes nothing, not even a failure report
        try:
            sheet_is_regular = args.adjudication.is_file() and not args.adjudication.is_symlink()
        except PermissionError as exc:
            raise SystemExit(f"adjudication sheet unreadable: {args.adjudication}: {exc}") from None
        if not sheet_is_regular:
            print(f"Error: strict provenance binding sheet absent or non-regular: {args.adjudication}", file=sys.stderr)
            return 1
        if sheet_containment:
            print(f"Error: adjudication sheet containment violation: {'; '.join(sheet_containment)}", file=sys.stderr)
            return 1
        provenance_verdict = verify_strict_provenance(sheet_bytes, args.sheet_provenance)
        if provenance_verdict["verdict"] != "bound":
            print(
                f"Error: strict provenance binding unbound for {args.adjudication}: {provenance_verdict['failure_reason']}",
                file=sys.stderr,
            )
            return 1

    try:
        text = build_closeout(
            REPO_ROOT,
            evidence_root,
            packet_dir,
            args.adjudication,
            provenance_verdict,
            strict_mode,
            adjudication_bytes=sheet_bytes,
            bound=bound,
        )
    except execution.ExecutionBindingError as exc:
        return execution.refuse(str(exc))
    except (SystemExit, OSError, RecursionError):
        if bound is not None:
            return execution.refuse("Werkzeug scoring evidence invalid or unreadable")
        raise
    payload = text.encode("utf-8")
    if bound is not None:
        return bound.finish(payload)

    if args.check:
        if not output.is_file():
            print(f"closeout report absent: {output}")
            return 1
        existing = output.read_bytes()
        if existing != payload:
            print(f"closeout report differs from deterministic regeneration: {output}")
            return 1
        print(json.dumps({"outcome": "verified", "report": str(output)}, sort_keys=True))
        return 0

    try:
        state = ec.write_bytes_once_or_identical(output, payload)
    except ec.SymlinkTargetRefused as exc:
        raise SystemExit(str(exc)) from None
    except ec.OverwriteConflict:
        raise SystemExit(f"refusing to overwrite differing existing report: {output}") from None
    print(json.dumps({"outcome": state, "report": str(output)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
