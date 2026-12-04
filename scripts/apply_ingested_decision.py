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
            refinement_actions.append(f"{row}: reformulate requires clause re-derivation — recorded as required work, never fabricated")

        affected = []
        for r in copy_reqs.get("requirements", []):
            if r.get("id") != row and r.get("id") in (record.get("affected_rows") or []):
                affected.append({"row": r["id"], "status": r.get("status"), "effect": "enumerated by the decision — no silent reclassification applied"})
        copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")

        spec_files = list((work / "mumei").glob("*.mm")) if (work / "mumei").is_dir() else []
        spec_edit = None
        narrowing_status = None
        if decision == "narrow_domain":
            restriction = record.get("domain_restriction")
            shape_problems = nd.validate_domain_restriction(restriction) if restriction is not None else ["domain_restriction absent from the validated decision record — narrowing content is exactly the human-typed restriction, never invented"]
            if shape_problems:
                narrowing_status = {"status": "not_established", "problems": shape_problems}
                refinement_actions.append(f"{row}: narrow_domain restriction absent or malformed — narrowing never invented, row stays open")
            else:
                target_spec = None
                for candidate in spec_files:
                    if f"atom {restriction['atom']}(" in candidate.read_text(encoding="utf-8"):
                        if target_spec is not None:
                            target_spec = "ambiguous"
                            break
                        target_spec = candidate
                if target_spec is None or target_spec == "ambiguous":
                    narrowing_status = {"status": "not_established", "problems": [f"atom {restriction['atom']!r} not locatable unambiguously in copied spec files — narrowing never guessed"]}
                    refinement_actions.append(f"{row}: atom not unambiguously locatable — narrowing never guessed, row stays open")
                else:
                    original_text = target_spec.read_text(encoding="utf-8")
                    narrowing_status = nd.apply_narrowing(original_text, atom=restriction["atom"], added_constraint=restriction["added_constraint"])
                    if narrowing_status["status"] == "strengthened":
                        target_spec.write_text(narrowing_status["spec_text"], encoding="utf-8")
                        spec_edit = {"mode": "strengthened", "spec_file": target_spec.name, "atom": restriction["atom"], "detail": narrowing_status.get("detail")}
                        refinement_actions.append(f"{row}: requires of atom {restriction['atom']} strengthened by exact human-typed constraint — mechanical conjunction only, never fabricated")
                    elif narrowing_status["status"] == "confirmatory":
                        spec_edit = {"mode": "confirmatory", "spec_file": target_spec.name, "atom": restriction["atom"], "detail": narrowing_status.get("detail")}
                        refinement_actions.append(f"{row}: narrowing already exact in copied spec — confirmatory narrow, no edit, never double-strengthened")
                    else:
                        refinement_actions.append(f"{row}: narrowing could not be applied — {'; '.join(narrowing_status.get('problems', []))}; row stays open")
        revalidation = {"status": "not_established", "reason": "no spec file in copied lane"}
        narrow_revalidation_needed = decision == "narrow_domain" and spec_edit is not None
        if spec_files and (decision in ("accept", "defer", "reject") or narrow_revalidation_needed):
            spec = spec_files[0]
            if narrow_revalidation_needed and spec_edit is not None:
                spec = work / "mumei" / spec_edit["spec_file"]
            try:
                proc = subprocess.run([mumei_bin, "verify", str(spec), "--json"], cwd=work / "mumei", text=True, capture_output=True, timeout=60, check=False)
                try:
                    verdict = json.loads(proc.stdout)
                    revalidation = {
                        "status": "measured",
                        "verifier_status": verdict.get("status"),
                        "spec_sha256": _sha256(spec.read_bytes()),
                        "spec_unchanged": _sha256(spec.read_bytes()) == _sha256((lane_dir / "mumei" / spec.name).read_bytes()),
                        "note": "re-validation of the byte-identical copied spec — finite verifier output, never correctness evidence",
                    }
                except json.JSONDecodeError:
                    revalidation = {"status": "not_established", "reason": "verifier output unparseable — fail closed"}
            except (subprocess.TimeoutExpired, OSError) as exc:
                revalidation = {"status": "not_established", "reason": f"verifier failed to run: {type(exc).__name__} — fail closed"}
        elif decision == "narrow_domain":
            revalidation = {"status": "not_established", "reason": "narrowing edit not applied — re-validation never run over an unapplied or fabricated narrowing"}
        elif decision == "reformulate":
            revalidation = {"status": "not_established", "reason": "reformulate requires clause re-derivation before re-validation — recorded, never fabricated"}

        if decision == "narrow_domain" and spec_edit is not None:
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                before_status_narrow = target.get("status")
                target["status"] = "formalized"
                copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")
                refinement_actions.append(f"{row}: status {before_status_narrow} -> formalized — narrowed domain re-validated by the real verifier (finite internal-consistency measurement only)")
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
