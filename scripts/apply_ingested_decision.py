"""Apply a validated human decision end-to-end on a copied lane (mumei-demo#560).

The full ingestion-to-refinement pipeline: offline event ingestion validation
-> decision application to a COPY of the lane -> re-validation of the copied
spec with the real verifier -> regenerated readiness diff -> versioned
refinement evidence. The REAL lane is never written: the runner digest-pins
the real lane before and after and fails closed if any byte changes.

In this slice no qualifying external decision event exists for any real row,
so the pipeline runs against fixture-recorded events on copied lanes only.
The machinery is identical to what a real qualifying event would use — the
only difference is the provenance of the pinned event record, which the
artifacts carry honestly (test-fixture vs retrieval-recorded).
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

import ingest_human_decision as ihd  # noqa: E402
import narrow_domain as nd  # noqa: E402
import reformulate as rf  # noqa: E402
import run_decision_rehearsal as rd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mumei-demo.human-decision-application/v0"


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def apply_decision(lane: str, row: str, event_path: Path, mumei_bin: str, output_dir: Path, *, policy_path: Path = ihd.POLICY_PATH) -> dict:
    lane_dir = ROOT / "scenarios" / lane
    # output must never land inside the lane — writing after the digest check
    # would defeat the real-lane-untouched guarantee
    try:
        output_dir.resolve().relative_to(lane_dir.resolve())
        return {"schema": SCHEMA, "status": "not_established", "problems": ["output directory is inside the migration lane — application artifacts never write into real-lane bytes, fail closed"]}
    except ValueError:
        pass
    before = rd.lane_digests(lane_dir)

    try:
        event = ihd.strict_loads(event_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"event record unreadable or ambiguous: {exc}"]}
    try:
        event_bytes = event_path.read_bytes()
    except OSError as exc:
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"event record unreadable: {exc}"]}
    try:
        policy = ihd.load_policy(policy_path)
        policy_bytes = policy_path.read_bytes()
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        return {"schema": SCHEMA, "status": "not_established", "problems": [f"actor policy unusable: {exc}"]}
    input_identities = {
        "event_record_sha256": _sha256(event_bytes),
        "actor_policy_sha256": _sha256(policy_bytes),
        "actor_policy_schema": policy.get("schema"),
        "authorized_actors": list(policy.get("authorized_actors", [])),
    }
    try:
        mumei_bin_resolved = str(Path(mumei_bin).resolve())
        mumei_bin_sha256 = _sha256(Path(mumei_bin).read_bytes()) if Path(mumei_bin).is_file() else None
    except OSError:
        mumei_bin_resolved = mumei_bin
        mumei_bin_sha256 = None

    reqs_doc = json.loads((lane_dir / "requirements.json").read_text(encoding="utf-8"))
    open_rows = rd.open_row_ids(reqs_doc)
    packet_path = lane_dir / "decision_packets" / f"{row}.json"
    if not packet_path.is_file():
        return {"schema": SCHEMA, "status": "not_established", "problems": ["decision packet absent — a decision answers exact packet bytes, fail closed"]}

    all_rows = {r["id"] for r in reqs_doc.get("requirements", []) if isinstance(r.get("id"), str)}
    ingestion = ihd.ingest_event(event, packet_bytes=packet_path.read_bytes(), open_rows=open_rows, lane=lane, row=row, policy=policy, all_rows=all_rows)
    if ingestion["status"] != "validated":
        return {"schema": SCHEMA, "status": "not_established", "problems": ingestion.get("problems", []), "ingestion": {k: v for k, v in ingestion.items() if k != "decision_record"}}
    record = ingestion["decision_record"]

    decision = record["decision"]
    with tempfile.TemporaryDirectory(prefix="human-decision-apply-") as tmp:
        work = Path(tmp) / "lane_copy"
        shutil.copytree(lane_dir, work, ignore=shutil.ignore_patterns(".mumei"))

        copy_reqs_path = work / "requirements.json"
        copy_reqs = json.loads(copy_reqs_path.read_text(encoding="utf-8"))
        target = next((r for r in copy_reqs.get("requirements", []) if r.get("id") == row), None)
        if target is None:
            return {"schema": SCHEMA, "status": "not_established", "problems": [f"row {row} absent from copied requirements — fail closed"]}
        before_status = target.get("status")

        refinement_actions = []
        if decision == "accept":
            target["status"] = "formalized"
            target["decision_provenance"] = f"human-external decision per {record['authority']['provenance']['url']} — business/domain decision only, never correctness or adequacy approval"
            refinement_actions.append(f"{row}: status {before_status} -> formalized")
        elif decision == "reject":
            target["status"] = "rejected"
            target["decision_provenance"] = f"human-external decision per {record['authority']['provenance']['url']} — business/domain decision only, never correctness or adequacy approval"
            refinement_actions.append(f"{row}: status {before_status} -> rejected")
        elif decision == "defer":
            refinement_actions.append(f"{row}: deferred — row stays open, no status change")
        elif decision == "narrow_domain":
            pass  # narrowing edit is applied after the copy write — see below
        elif decision == "reformulate":
            pass  # reformulation edit is applied after the copy write — see below

        affected = []
        for r in copy_reqs.get("requirements", []):
            if r.get("id") != row and r.get("id") in (record.get("affected_rows") or []):
                affected.append({"row": r["id"], "status": r.get("status"), "effect": "enumerated by the decision — no silent reclassification applied"})
        copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")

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
            if spec_edit_needed and spec_edit is not None:
                edited_names = sorted(spec_edit.get("spec_files") or [spec_edit.get("spec_file")])
                verify_specs = [work / "mumei" / n for n in edited_names]
            else:
                verify_specs = [spec_files[0]]
            per_file = []
            run_error = None
            for spec in verify_specs:
                try:
                    proc = subprocess.run([mumei_bin, "verify", str(spec), "--json"], cwd=work / "mumei", text=True, capture_output=True, timeout=60, check=False)
                    try:
                        verdict = json.loads(proc.stdout)
                        per_file.append({
                            "spec_file": spec.name,
                            "verifier_status": verdict.get("status"),
                            "spec_sha256": _sha256(spec.read_bytes()),
                        })
                    except json.JSONDecodeError:
                        per_file.append({"spec_file": spec.name, "verifier_status": "unparseable"})
                except (subprocess.TimeoutExpired, OSError) as exc:
                    run_error = type(exc).__name__
                    break
            if run_error is not None:
                revalidation = {"status": "not_established", "reason": f"verifier failed to run: {run_error} — fail closed"}
            elif any(f["verifier_status"] in (None, "unparseable") for f in per_file):
                revalidation = {"status": "not_established", "reason": "verifier output unparseable — fail closed", "per_file": per_file}
            elif per_file:
                revalidation = {
                    "status": "measured",
                    "verifier_status": "success" if all(f["verifier_status"] == "success" for f in per_file) else "failed",
                    "per_file": per_file,
                    "note": "re-validation of the edited copied spec — finite verifier output, never correctness evidence; every edited file must verify for measured success",
                }
                if len(per_file) == 1:
                    # consumer-compatible top-level shape (mumei-audit-consumer-pilot#115
                    # re-computes these exact fields as a digest-binding contract):
                    # spec_sha256 is the sha of the verified copied spec bytes after any
                    # edit; spec_unchanged is the byte comparison against the real lane
                    single = per_file[0]
                    spec_path = work / "mumei" / single["spec_file"]
                    revalidation["spec_sha256"] = single["spec_sha256"]
                    revalidation["spec_unchanged"] = single["spec_sha256"] == _sha256((lane_dir / "mumei" / single["spec_file"]).read_bytes())
                # multi-file: top-level single-file fields are intentionally absent —
                # a single sha cannot represent multiple edited files honestly; consumers
                # must read per_file. Never a fabricated aggregate.
        elif decision in ("narrow_domain", "reformulate"):
            revalidation = {"status": "not_established", "reason": "spec edit not applied — re-validation never run over an unapplied or fabricated edit"}

        if decision in ("narrow_domain", "reformulate") and spec_edit is not None:
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                before_status_edit = target.get("status")
                target["status"] = "formalized"
                copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")
                refinement_actions.append(f"{row}: status {before_status_edit} -> formalized — edited spec re-validated by the real verifier (finite internal-consistency measurement only)")
            else:
                refinement_actions.append(f"{row}: re-validation not measured-success — row stays {target.get('status')!r}, never closed on failed or absent verification")

        copy_rows = copy_reqs.get("requirements", [])
        still_open = sorted(r["id"] for r in copy_rows if r.get("status") in rd.OPEN_STATUSES)
        readiness_diff = {
            "before_open_rows": sorted(rd.open_row_ids(reqs_doc)),
            "after_open_rows": still_open,
            "row_status_change": {"row": row, "before": before_status, "after": target["status"]},
        }

        after = rd.lane_digests(lane_dir)
        if before != after:
            return {"schema": SCHEMA, "status": "not_established", "problems": ["REAL LANE BYTES CHANGED during application — machinery boundary violated, fail closed"]}

        output_dir.mkdir(parents=True, exist_ok=True)
        artifact = {
            "schema": SCHEMA,
            "status": "applied_to_copy",
            "report_only": True,
            "lane": lane,
            "row": row,
            "decision": decision,
            "event_record_provenance": event.get("record_provenance"),
            "input_identities": input_identities,
            "verifier_binary": {"path": mumei_bin_resolved, "sha256": mumei_bin_sha256},
            "external_event_chain_classification": ingestion["external_event_chain_classification"],
            "real_lane_untouched": True,
            "refinement_actions": refinement_actions,
            "cross_row_effects": affected,
            "narrowing": narrowing_status if decision == "narrow_domain" else None,
            "reformulation": reformulation_status if decision == "reformulate" else None,
            "spec_edit": spec_edit,
            "revalidation": revalidation,
            "readiness_diff": readiness_diff,
            "boundary": (
                "application evidence for a copied lane — even a verified human decision is a business/domain "
                "decision record only: never approval, correctness, production or business adequacy, or "
                "semantic-equivalence evidence. Real-lane closure requires the same pipeline with a real "
                "qualifying external event and is a separate operational act"
            ),
        }
        text = json.dumps(artifact, indent=2) + "\n"
        (output_dir / "application.json").write_text(text, encoding="utf-8")
        (output_dir / "requirements.after.json").write_text(copy_reqs_path.read_text(encoding="utf-8"), encoding="utf-8")
        if rd.lane_digests(lane_dir) != before:
            return {"schema": SCHEMA, "status": "not_established", "problems": ["REAL LANE BYTES CHANGED by artifact writing — machinery boundary violated, fail closed"]}
        return artifact


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lane", required=True)
    parser.add_argument("--row", required=True)
    parser.add_argument("--event", type=Path, required=True)
    parser.add_argument("--mumei-bin", default="mumei")
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    result = apply_decision(args.lane, args.row, args.event, args.mumei_bin, args.output_dir)
    print(json.dumps(result, indent=2)[:2000])
    return 0 if result.get("status") == "applied_to_copy" else 1


if __name__ == "__main__":
    sys.exit(main())
