"""Decision-to-refinement rehearsal loop for open migration rows (mumei-demo#556).

Executes the mechanical loop that WOULD consume a real externally inspectable
decision — end-to-end, on a COPY of the lane fixture, with an explicitly
synthetic agent-authored decision. The loop: validate the decision record,
apply it to the copied requirements, enumerate cross-row effects, re-validate
the copied spec with the real verifier, regenerate readiness evidence for the
copy, and emit the byte-stable diff of what would change.

Authority boundary, machine-enforced: this runner accepts ONLY
agent-authored-rehearsal records, and every output artifact is labeled
rehearsal-only. The real lane is never touched — the runner verifies input
digests before and after and fails closed if any real-lane byte changes.
A human-external record is NOT accepted here: ingestion of a real decision
uses the same machinery minus the rehearsal labels, and that path does not
exist yet by design — closing any real row requires a separate concrete
human decision event.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import formalization_support as fs
import narrow_domain as nd
import reformulate as rf
import validate_decision_record as vdr  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mumei-demo.decision-refinement-rehearsal/v0"


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def lane_digests(lane_dir: Path) -> dict[str, str]:
    out = {}
    for f in sorted(lane_dir.rglob("*")):
        if f.is_file() and ".mumei" not in f.parts:
            out[str(f.relative_to(lane_dir))] = _sha256(f.read_bytes())
    return out


OPEN_STATUSES = {"needs_review", "unformalized"}
RECORDED_ACCEPT_PREFIX = "human decision accept per "
RECORDED_DECISION_SUFFIX = (
    " — business/domain decision record only; "
    "never correctness, adequacy, approval, or semantic-equivalence evidence"
)


def recorded_accept_decision(row: dict) -> bool:
    """The row carries exactly the recorded human-accept decision marker.

    The marker is a business/domain decision record only. A later disclosed
    formalization application may change row status without rewriting the
    historical decision text, so this predicate is intentionally independent
    of current status.
    """
    decision = row.get("decision")
    if not isinstance(decision, str):
        return False
    if not decision.startswith(RECORDED_ACCEPT_PREFIX) or not decision.endswith(RECORDED_DECISION_SUFFIX):
        return False
    url = decision[len(RECORDED_ACCEPT_PREFIX):-len(RECORDED_DECISION_SUFFIX)]
    return any(vdr._valid_provenance_url(url, kind) for kind in vdr.HUMAN_PROVENANCE_KINDS)


def accepted_without_formalization(row: dict) -> bool:
    return row.get("status") == "unformalized" and recorded_accept_decision(row)


def is_open_row(row: dict) -> bool:
    return row.get("status") in OPEN_STATUSES and not accepted_without_formalization(row)


def open_row_ids(reqs_doc: dict) -> set[str]:
    """Open rows a decision may target: both needs_review and unformalized.
    Decision packets exist for both statuses — treating unformalized rows as
    closed would silently reject legitimate decisions."""
    return {r["id"] for r in reqs_doc.get("requirements", []) if is_open_row(r)}


def run_rehearsal(lane: str, row: str, record_path: Path, mumei_bin: str, output_dir: Path) -> dict:
    lane_dir = ROOT / "scenarios" / lane
    problems: list[str] = []
    before = lane_digests(lane_dir)

    # --- load and validate the decision record
    try:
        record = json.loads(record_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"decision record unreadable: {exc}"]}
    authority = (record.get("authority") or {}).get("class") if isinstance(record, dict) else None
    if authority != "agent-authored-rehearsal":
        return {
            "schema": SCHEMA, "status": "not_established",
            "problems": [f"authority class {authority!r} — the rehearsal loop accepts only agent-authored-rehearsal records; real-lane ingestion of human decisions does not exist yet by design"],
        }
    reqs_doc = json.loads((lane_dir / "requirements.json").read_text(encoding="utf-8"))
    open_rows = open_row_ids(reqs_doc)
    packet_path = lane_dir / "decision_packets" / f"{row}.json"
    if not packet_path.is_file():
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"decision packet {row}.json absent or unreadable in the lane — a decision answers exact packet bytes, fail closed"]}
    packet_bytes = packet_path.read_bytes()
    problems.extend(vdr.validate_record(record, packet_bytes=packet_bytes, open_rows=open_rows, lane=lane))
    if problems:
        return {"schema": SCHEMA, "status": "not_established", "problems": problems}

    decision = record["decision"]
    traceability_path = lane_dir / "agent_traceability.json"
    traceability_sha256 = _sha256(traceability_path.read_bytes()) if traceability_path.is_file() else None
    formalization_assessment = {"status": "not_applicable", "problems": []}
    formalization_recheck = None
    if decision == "accept":
        try:
            formalization_assessment = fs.assess_packet_formalization(
                packet_bytes,
                root=ROOT,
                lane=lane,
                row=row,
                trace_path=lane_dir / "agent_traceability.json",
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            return {"schema": SCHEMA, "status": "not_established", "problems": [f"formalization evidence unreadable: {exc}"]}
        if formalization_assessment["status"] == "invalid":
            return {
                "schema": SCHEMA,
                "status": "not_established",
                "problems": [f"formalization support invalid: {problem}" for problem in formalization_assessment["problems"]],
            }
        if formalization_assessment["status"] == "valid":
            recheck_problems = fs.recheck_support_certificates(formalization_assessment["support"], root=ROOT, mumei_bin=mumei_bin)
            if recheck_problems:
                return {
                    "schema": SCHEMA,
                    "status": "not_established",
                    "problems": [f"formalization consumer recheck failed: {problem}" for problem in recheck_problems],
                }
            formalization_recheck = {
                "method": "mumei_verify_cert",
                "status": "passed",
                "read_only": True,
                "producer_text_executed": False,
                "certificates": [
                    {
                        "path": certificate.get("path"),
                        "sha256": certificate.get("sha256"),
                        "contract_path": certificate.get("contract_path"),
                        "contract_sha256": certificate.get("contract_sha256"),
                    }
                    for certificate in formalization_assessment["support"]["consumer_recheck"]["certificates"]
                ],
            }
    unformalized_accept = decision == "accept" and formalization_assessment["status"] != "valid"
    with tempfile.TemporaryDirectory(prefix="decision-rehearsal-") as tmp:
        work = Path(tmp) / "lane_copy"
        shutil.copytree(lane_dir, work, ignore=shutil.ignore_patterns(".mumei"))

        # --- apply the decision to the copied requirements
        copy_reqs_path = work / "requirements.json"
        copy_reqs = json.loads(copy_reqs_path.read_text(encoding="utf-8"))
        target = None
        for r in copy_reqs.get("requirements", []):
            if r.get("id") == row:
                target = r
                break
        if target is None:
            return {"schema": SCHEMA, "status": "not_established", "problems": [f"row {row} absent from copied requirements — fail closed"]}

        before_status = target.get("status")
        refinement_actions = []
        if decision in ("accept", "reject"):
            pass  # decided-status transitions apply only after measured-success re-validation — see below
        elif decision == "defer":
            refinement_actions.append(f"{row}: deferred — row stays open, no status change")
        elif decision == "narrow_domain":
            pass  # narrowing edit applied after the copy write — see below
        elif decision == "reformulate":
            pass  # reformulation edit applied after the copy write — see below

        # --- cross-row impact enumeration: rows sharing the requirement text's
        # domain surface. honest enumeration, never silent reclassification
        affected = []
        for r in copy_reqs.get("requirements", []):
            if r.get("id") != row and r.get("id") in (record.get("affected_rows") or []):
                affected.append({"row": r["id"], "status": r.get("status"), "effect": "enumerated by the decision record — no silent reclassification applied"})
        copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")

        # --- re-validation: verify the copied spec with the real verifier.
        # the rehearsal never weakens a spec to pass — the copy is byte-identical
        # unless the decision itself rewrites clauses (narrow_domain/reformulate
        # record required re-derivation instead of fabricating text)
        spec_files = list((work / "mumei").glob("*.mm")) if (work / "mumei").is_dir() else []
        spec_edit = None
        narrowing_status = None
        reformulation_status = None
        if decision == "narrow_domain":
            narrowing_status, spec_edit, narrow_actions = nd.apply_decision_narrowing(record, spec_files)
            refinement_actions.extend(narrow_actions)
        elif decision == "reformulate":
            reformulation_status, spec_edit, reform_actions = rf.apply_decision_reformulation(record, spec_files)
            refinement_actions.extend(reform_actions)
        revalidation = {"status": "not_established", "reason": "no spec file in copied lane"}
        spec_edit_needed = decision in ("narrow_domain", "reformulate") and spec_edit is not None
        if spec_files and (decision in ("accept", "defer", "reject") or spec_edit_needed):
            # measurement isolation: verifier build artifacts stay in a throwaway
            # copy even though rehearsal only emits selected artifacts
            verify_root = Path(tmp) / "verify_copy_mumei"
            shutil.copytree(work / "mumei", verify_root)
            selection_problems = []
            if spec_edit_needed and spec_edit is not None:
                edited_names = sorted(spec_edit.get("spec_files") or [spec_edit.get("spec_file")])
                verify_specs = [verify_root / n for n in edited_names]
            else:
                try:
                    packet_doc = fs.strict_loads(packet_bytes.decode("utf-8"))
                    selected_specs, selection_problems = fs.select_copied_lane_specs(packet_doc, root=ROOT, lane=lane, spec_files=spec_files)
                    verify_specs = [verify_root / spec.name for spec in selected_specs]
                except (ValueError, UnicodeDecodeError) as exc:
                    verify_specs = []
                    selection_problems = [f"packet malformed while resolving the copied-lane validation set: {exc}"]
            per_file = []
            run_error = None
            for spec in verify_specs:
                try:
                    proc = subprocess.run([mumei_bin, "verify", str(spec), "--json"], cwd=verify_root, text=True, capture_output=True, timeout=60, check=False)
                    try:
                        verdict = json.loads(proc.stdout)
                        per_file.append({
                            "spec_file": spec.name,
                            "verifier_status": verdict.get("status") if proc.returncode == 0 else "failed",
                            "verifier_reported_status": verdict.get("status"),
                            "exit_code": proc.returncode,
                            "spec_sha256": _sha256(spec.read_bytes()),
                        })
                    except json.JSONDecodeError:
                        per_file.append({
                            "spec_file": spec.name,
                            "verifier_status": "unparseable",
                            "verifier_reported_status": None,
                            "exit_code": proc.returncode,
                            "spec_sha256": _sha256(spec.read_bytes()),
                        })
                except (subprocess.TimeoutExpired, OSError) as exc:
                    run_error = type(exc).__name__
                    break
            if selection_problems:
                revalidation = {
                    "status": "not_established",
                    "reason": "multiple copied-lane .mm files without an exact digest-bound validation artifact set — ambiguity fails closed: " + "; ".join(selection_problems),
                }
            elif run_error is not None:
                revalidation = {"status": "not_established", "reason": f"verifier failed to run: {run_error} — fail closed"}
            elif any(f["verifier_status"] in (None, "unparseable") for f in per_file):
                revalidation = {"status": "not_established", "reason": "verifier output unparseable — fail closed", "per_file": per_file}
            elif per_file:
                revalidation = {
                    "status": "measured",
                    "verifier_status": "success" if all(f["verifier_status"] == "success" for f in per_file) else "failed",
                    "per_file": per_file,
                    "note": "rehearsal re-validation of the copied spec — finite verifier output, never correctness evidence; every edited file must verify for measured success",
                }
                if len(per_file) == 1:
                    # consumer-compatible top-level shape (see apply_ingested_decision) —
                    # spec_sha256 is the sha of the verified copied spec bytes after any
                    # edit; spec_unchanged is the byte comparison against the real lane
                    single = per_file[0]
                    revalidation["spec_sha256"] = single["spec_sha256"]
                    revalidation["spec_unchanged"] = single["spec_sha256"] == _sha256((lane_dir / "mumei" / single["spec_file"]).read_bytes())
                # multi-file: top-level single-file fields intentionally absent — a single
                # sha cannot represent multiple edited files honestly; consumers read per_file
        elif decision in ("narrow_domain", "reformulate"):
            revalidation = {"status": "not_established", "reason": "spec edit not applied — re-validation never run over an unapplied or fabricated edit (rehearsal)"}

        if decision in ("accept", "reject"):
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                if decision == "accept":
                    target["status"] = "unformalized" if unformalized_accept else "formalized"
                else:
                    target["status"] = "rejected"
                target["decision_provenance"] = "REHEARSAL ONLY — synthetic agent-authored decision, never human approval"
                copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")
                refinement_actions.append(f"{row}: status {before_status} -> {target['status']} (rehearsal)")
            else:
                refinement_actions.append(
                    f"{row}: re-validation not measured-success (status {revalidation.get('status')!r}, "
                    f"verifier {revalidation.get('verifier_status', revalidation.get('reason', 'not run'))!r}) — "
                    f"row stays {target.get('status')!r}, never closed on failed or absent verification (rehearsal)"
                )

        # --- regenerated readiness for the copy: recompute classification
        # visibility honestly — the copy's readiness is derived, never edited
        if decision in ("narrow_domain", "reformulate") and spec_edit is not None:
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                before_status_narrow = target.get("status")
                target["status"] = "formalized"
                copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")
                refinement_actions.append(f"{row}: status {before_status_narrow} -> formalized — edited spec re-validated (rehearsal measurement only, never correctness evidence)")
            else:
                refinement_actions.append(f"{row}: re-validation not measured-success — row stays open (rehearsal)")

        still_open = sorted(open_row_ids(copy_reqs))
        classification_diff = {
            "before_open_rows": sorted(open_row_ids(reqs_doc)),
            "after_open_rows": still_open,
            "row_status_change": {"row": row, "before": before_status, "after": target["status"]},
        }

        after = lane_digests(lane_dir)
        lane_untouched = before == after
        if not lane_untouched:
            return {"schema": SCHEMA, "status": "not_established", "problems": ["REAL LANE BYTES CHANGED during rehearsal — machinery boundary violated, fail closed"]}

        output_dir.mkdir(parents=True, exist_ok=True)
        rehearsal_record = {
            "schema": SCHEMA,
            "status": "rehearsed",
            "report_only": True,
            "rehearsal_only": True,
            "lane": lane,
            "row": row,
            "decision": decision,
            "authority_class": "agent-authored-rehearsal",
            "formalization_gate": {
                "status": formalization_assessment["status"],
                "support": fs.support_evidence_reference(formalization_assessment.get("support")),
                "traceability_sha256": traceability_sha256,
                "consumer_recheck": formalization_recheck,
                "boundary": "rehearsal validation-chain support is a synthetic copied-lane mechanical gate only — never approval, correctness, production acceptance, business adequacy, host equivalence, or semantic-equivalence evidence",
            },
            "authority_boundary": (
                "REHEARSAL ONLY — the decision is synthetic and agent-authored; commit authorship is not human "
                "review; nothing here is approval, correctness, adequacy, or semantic-equivalence evidence; "
                "the real lane's open rows are unchanged; closing any real row requires a separate externally "
                "inspectable human decision event ingested through machinery that does not exist yet"
            ),
            "real_lane_untouched": lane_untouched,
            "packet_binding": record.get("packet_binding"),
            "refinement_actions": refinement_actions,
            "cross_row_effects": affected,
            "narrowing": narrowing_status if decision == "narrow_domain" else None,
            "reformulation": reformulation_status if decision == "reformulate" else None,
            "spec_edit": spec_edit,
            "revalidation": revalidation,
            "readiness_diff": classification_diff,
            "decision_record": record,
        }
        text = json.dumps(rehearsal_record, indent=2) + "\n"
        (output_dir / "rehearsal.json").write_text(text, encoding="utf-8")
        (output_dir / "requirements.after.json").write_text(copy_reqs_path.read_text(encoding="utf-8"), encoding="utf-8")
        return rehearsal_record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--row", required=True)
    parser.add_argument("--record", type=Path, required=True)
    parser.add_argument("--mumei-bin", default="mumei")
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = run_rehearsal(args.lane, args.row, args.record, args.mumei_bin, args.output_dir)
    print(json.dumps({k: v for k, v in result.items() if k != "decision_record"}, indent=2)[:2000])
    return 0 if result.get("status") == "rehearsed" else 1


if __name__ == "__main__":
    sys.exit(main())
