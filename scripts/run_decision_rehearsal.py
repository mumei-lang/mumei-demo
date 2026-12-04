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

import narrow_domain as nd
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


def open_row_ids(reqs_doc: dict) -> set[str]:
    """Open rows a decision may target: both needs_review and unformalized.
    Decision packets exist for both statuses — treating unformalized rows as
    closed would silently reject legitimate decisions."""
    return {r["id"] for r in reqs_doc.get("requirements", []) if r.get("status") in OPEN_STATUSES}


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
        if decision == "accept":
            target["status"] = "formalized"
            target["decision_provenance"] = "REHEARSAL ONLY — synthetic agent-authored decision, never human approval"
            refinement_actions.append(f"{row}: status {before_status} -> formalized (rehearsal)")
        elif decision == "reject":
            target["status"] = "rejected"
            target["decision_provenance"] = "REHEARSAL ONLY — synthetic agent-authored decision, never human approval"
            refinement_actions.append(f"{row}: status {before_status} -> rejected (rehearsal)")
        elif decision == "defer":
            refinement_actions.append(f"{row}: deferred — row stays open, no status change")
        elif decision == "narrow_domain":
            pass  # narrowing edit applied after the copy write — see below
        elif decision == "reformulate":
            # conservative: reformulation requires re-derived clauses
            # the rehearsal does not fabricate — record the required re-derivation
            # instead of inventing clause text
            refinement_actions.append(f"{row}: reformulate requires clause re-derivation — recorded as required work, never fabricated")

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
        if decision == "narrow_domain":
            restriction = record.get("domain_restriction")
            shape_problems = nd.validate_domain_restriction(restriction) if restriction is not None else ["domain_restriction absent — narrowing content is exactly the human-typed restriction, never invented (rehearsal)"]
            if shape_problems:
                narrowing_status = {"status": "not_established", "problems": shape_problems}
                refinement_actions.append(f"{row}: narrow_domain restriction absent or malformed — narrowing never invented, row stays open (rehearsal)")
            else:
                target_spec = None
                for candidate in spec_files:
                    if f"atom {restriction['atom']}(" in candidate.read_text(encoding="utf-8"):
                        if target_spec is not None:
                            target_spec = "ambiguous"
                            break
                        target_spec = candidate
                if target_spec is None or target_spec == "ambiguous":
                    narrowing_status = {"status": "not_established", "problems": [f"atom {restriction['atom']!r} not locatable unambiguously — narrowing never guessed (rehearsal)"]}
                    refinement_actions.append(f"{row}: atom not unambiguously locatable — row stays open (rehearsal)")
                else:
                    narrowing_status = nd.apply_narrowing(target_spec.read_text(encoding="utf-8"), atom=restriction["atom"], added_constraint=restriction["added_constraint"])
                    if narrowing_status["status"] == "strengthened":
                        target_spec.write_text(narrowing_status["spec_text"], encoding="utf-8")
                        spec_edit = {"mode": "strengthened", "spec_file": target_spec.name, "atom": restriction["atom"]}
                        refinement_actions.append(f"{row}: requires strengthened by exact typed constraint — mechanical conjunction only (rehearsal)")
                    elif narrowing_status["status"] == "confirmatory":
                        spec_edit = {"mode": "confirmatory", "spec_file": target_spec.name, "atom": restriction["atom"]}
                        refinement_actions.append(f"{row}: narrowing already exact — confirmatory, no edit (rehearsal)")
                    else:
                        refinement_actions.append(f"{row}: narrowing not applied — {'; '.join(narrowing_status.get('problems', []))} (rehearsal)")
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
                        "note": "rehearsal re-validation of the byte-identical copied spec — finite verifier output, never correctness evidence",
                    }
                except json.JSONDecodeError:
                    revalidation = {"status": "not_established", "reason": "verifier output unparseable — fail closed"}
            except (subprocess.TimeoutExpired, OSError) as exc:
                revalidation = {"status": "not_established", "reason": f"verifier failed to run: {type(exc).__name__} — fail closed"}
        elif decision == "narrow_domain":
            revalidation = {"status": "not_established", "reason": "narrowing edit not applied — re-validation never run over an unapplied or fabricated narrowing (rehearsal)"}
        elif decision == "reformulate":
            revalidation = {"status": "not_established", "reason": "reformulate requires clause re-derivation before re-validation — recorded, never fabricated"}

        # --- regenerated readiness for the copy: recompute classification
        # visibility honestly — the copy's readiness is derived, never edited
        if decision == "narrow_domain" and spec_edit is not None:
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                before_status_narrow = target.get("status")
                target["status"] = "formalized"
                copy_reqs_path.write_text(json.dumps(copy_reqs, indent=2) + "\n", encoding="utf-8")
                refinement_actions.append(f"{row}: status {before_status_narrow} -> formalized — narrowed domain re-validated (rehearsal measurement only, never correctness evidence)")
            else:
                refinement_actions.append(f"{row}: re-validation not measured-success — row stays open (rehearsal)")

        copy_rows = copy_reqs.get("requirements", [])
        still_open = sorted(r["id"] for r in copy_rows if r.get("status") in OPEN_STATUSES)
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
