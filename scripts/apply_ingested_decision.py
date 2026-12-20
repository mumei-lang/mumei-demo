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
import copy
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import formalization_support as fs  # noqa: E402
import ingest_human_decision as ihd  # noqa: E402
import narrow_domain as nd  # noqa: E402
import reformulate as rf  # noqa: E402
import run_decision_rehearsal as rd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "mumei-demo.human-decision-application/v0"


def _sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _state_copy_digests(lane_dir: Path) -> dict[str, str]:
    out = {}
    for f in sorted(lane_dir.rglob("*")):
        if f.is_file():
            out[str(f.relative_to(lane_dir))] = _sha256(f.read_bytes())
    return out


def _find_row_span(text: str, row: str):
    """Byte-exact span of the row object inside the requirements array, located with a
    real JSON parser (string-safe) — never regex over structure. Returns (start, end)
    or None when the row is absent or ambiguous; callers fail closed on None."""
    import re as _re
    m = _re.search(r'"requirements"\s*:\s*\[', text)
    if m is None:
        return None
    dec = json.JSONDecoder()
    pos = m.end()
    found = None
    while pos < len(text):
        while pos < len(text) and text[pos] in " \t\r\n,":
            pos += 1
        if pos >= len(text) or text[pos] == "]":
            break
        try:
            obj, end = dec.raw_decode(text, pos)
        except json.JSONDecodeError:
            return None
        if isinstance(obj, dict) and obj.get("id") == row:
            if found is not None:
                return None  # duplicate row id — ambiguous, fail closed
            found = (pos, end)
        pos = end
    return found


def _escape_json_string(value: str, file_text: str) -> str:
    """JSON-string escaping matching the file's existing convention: raw non-ASCII
    when the file already carries raw non-ASCII bytes, ASCII escapes otherwise."""
    ensure_ascii = not any(ord(c) > 127 for c in file_text)
    return json.dumps(value, ensure_ascii=ensure_ascii)[1:-1]


def _replace_field_value(span: str, field: str, new_value: str, file_text: str):
    """Replace the JSON string value of `field` inside a row-object byte span,
    preserving all formatting. Returns (new_span, old_value) or (None, None) when
    the field is absent or not a simple string — callers treat absence as no-op
    and never invent keys."""
    import re as _re
    m = _re.search(r'"' + _re.escape(field) + r'"\s*:\s*"((?:[^"\\]|\\.)*)"', span)
    if m is None:
        return None, None
    old_raw = m.group(1)
    try:
        old_value = json.loads('"' + old_raw + '"')
    except json.JSONDecodeError:
        return None, None
    if not isinstance(old_value, str):
        return None, None
    new_raw = _escape_json_string(new_value, file_text)
    new_span = span[:m.start(1)] + new_raw + span[m.end(1):]
    return new_span, old_value


BOUNDARY_MARKER = "no recorded human decision exists"
BOUNDARY_SCOPED = "no recorded human decision exists for the rows still recorded open/pending"


def apply_decided_row_transition(text: str, row: str, decision: str, url: str, *, unformalized_accept: bool = False):
    """Byte-exact transition of a decided row inside requirements.json bytes:
    status transition plus canonical honest rewording of any pre-decision
    decision/business_decision content fields (leaving OPEN/pending text beside a
    formalized status would be a stale contradiction). An accept without
    formalization inserts a decision field if needed. Never touches other rows
    or claims approval or adequacy. Also scopes the
    document-level evidence_boundary marker to the rows still open when present.
    Returns (new_text, row_field_changes, document_field_changes) or raises
    ValueError — callers fail closed."""
    span = _find_row_span(text, row)
    if span is None:
        raise ValueError(f"row {row} byte span absent or ambiguous — fail closed")
    start, end = span
    row_text = text[start:end]
    changes = []

    dec = json.JSONDecoder()
    obj, _ = dec.raw_decode(text, start)
    old_status = obj.get("status")
    new_status = {"accept": "formalized", "reject": "rejected", "narrow_domain": "formalized", "reformulate": "formalized"}.get(decision)
    if unformalized_accept:
        new_status = "unformalized"
    if new_status is None:
        raise ValueError(f"decision {decision!r} carries no decided-status transition")

    new_row, old = _replace_field_value(row_text, "status", new_status, text)
    if new_row is None:
        raise ValueError(f"row {row} status field absent or non-string — fail closed")
    if old != new_status:
        changes.append({"row": row, "field": "status", "before": old, "after": new_status,
                        "reason": "decision transition"})
    row_text = new_row

    decided_wording = (
        f"human decision {decision} per {url}{rd.RECORDED_DECISION_SUFFIX}"
    )
    business_wording = (
        f"DECIDED — human decision {decision} recorded; business/domain decision record only, "
        "adequacy never established"
    )
    for field, wording in (("decision", decided_wording), ("business_decision", business_wording)):
        new_row, old = _replace_field_value(row_text, field, wording, text)
        if new_row is None and unformalized_accept and field == "decision":
            if field in obj:
                raise ValueError("unformalized row decision must be a string")
            pos = len(row_text.rstrip()[:-1].rstrip())
            new_row = row_text[:pos] + ', "decision": "' + _escape_json_string(wording, text) + '"' + row_text[pos:]
        if new_row is not None and old != wording:
            changes.append({"row": row, "field": field, "before": old, "after": wording,
                            "reason": "pre-decision OPEN/pending content would contradict the decided status — canonical honest rewording, never approval/adequacy vocabulary"})
            row_text = new_row

    new_text = text[:start] + row_text + text[end:]

    doc_changes = []
    if BOUNDARY_MARKER in new_text and BOUNDARY_SCOPED not in new_text:
        new_text = new_text.replace(BOUNDARY_MARKER, BOUNDARY_SCOPED, 1)
        doc_changes.append({"field": "evidence_boundary", "before": BOUNDARY_MARKER, "after": BOUNDARY_SCOPED,
                            "reason": "post-decision the unscoped claim is overbroad — scoped to remaining open rows"})

    # integrity: the result must still parse and differ only inside the target row
    # plus the boundary marker — verified by the caller's downstream validation
    json.loads(new_text)
    return new_text, changes, doc_changes


def _classify_copy_mutations(before: dict, after: dict) -> dict:
    """Classify the byte-diff of the copied lane with zero name-based exceptions.

    Every pre-existing input file whose digest changed or which was deleted is a
    mutation — regardless of its name. A file sharing a name with a verifier build
    artifact gets no exemption: if a lane tracks such a file as an input, its
    modification is honestly listed. Additions (absent at input, present after) are
    reported under the provenance-neutral key copy_additions: bytes alone cannot
    establish what generated them, so the machinery never asserts a provenance it
    cannot prove.
    """
    files_changed = sorted(rel for rel in before if before.get(rel) != after.get(rel))
    copy_additions = sorted(rel for rel in after if rel not in before)
    return {"files_changed": files_changed, "copy_additions": copy_additions}


def _requirements_non_target_mutations(before: dict, after: dict, row: str) -> list[str]:
    problems = []
    before_rows = before.get("requirements")
    after_rows = after.get("requirements")
    if not isinstance(before_rows, list) or not isinstance(after_rows, list):
        return ["copied requirements structure malformed"]
    if {k: v for k, v in before.items() if k != "requirements"} != {k: v for k, v in after.items() if k != "requirements"}:
        problems.append("top-level requirements metadata outside the requirements array changed")
    if len(before_rows) != len(after_rows):
        problems.append("requirements row count changed")
        return problems
    for index, (before_row, after_row) in enumerate(zip(before_rows, after_rows, strict=True)):
        if isinstance(before_row, dict) and before_row.get("id") == row:
            continue
        if before_row != after_row:
            problems.append(f"non-target requirements row changed at index {index}")
    return problems


def _hidden_copy_mutations(before: dict, after: dict, allowed_changed: set[str]) -> list[str]:
    hidden = []
    hidden.extend(f"modified:{rel}" for rel in sorted(before) if rel in after and before[rel] != after[rel] and rel not in allowed_changed)
    hidden.extend(f"added:{rel}" for rel in sorted(after) if rel not in before)
    hidden.extend(f"removed:{rel}" for rel in sorted(before) if rel not in after)
    return hidden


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
    packet_bytes = packet_path.read_bytes()
    input_identities["packet_sha256"] = _sha256(packet_bytes)
    input_identities["requirements_sha256"] = before["requirements.json"]
    ingestion = ihd.ingest_event(event, packet_bytes=packet_bytes, open_rows=open_rows, lane=lane, row=row, policy=policy, all_rows=all_rows)
    if ingestion["status"] != "validated":
        return {"schema": SCHEMA, "status": "not_established", "problems": ingestion.get("problems", []), "ingestion": {k: v for k, v in ingestion.items() if k != "decision_record"}}
    record = ingestion["decision_record"]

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
    with tempfile.TemporaryDirectory(prefix="human-decision-apply-") as tmp:
        work = Path(tmp) / "lane_copy"
        shutil.copytree(lane_dir, work, ignore=shutil.ignore_patterns(".mumei"))

        copy_input_digests = _state_copy_digests(work)
        copy_reqs_path = work / "requirements.json"
        copy_reqs = json.loads(copy_reqs_path.read_text(encoding="utf-8"))
        input_copy_reqs = copy.deepcopy(copy_reqs)
        target = next((r for r in copy_reqs.get("requirements", []) if r.get("id") == row), None)
        if target is None:
            return {"schema": SCHEMA, "status": "not_established", "problems": [f"row {row} absent from copied requirements — fail closed"]}
        before_status = target.get("status")
        decision_url = record["authority"]["provenance"]["url"]

        refinement_actions = []
        row_field_changes = []
        document_field_changes = []

        def _apply_transition() -> bool:
            """Byte-exact decided-row transition on the copied requirements bytes:
            status flip + canonical honest rewording of pre-decision content fields +
            evidence_boundary scoping — the copy IS the complete final landing state,
            never an approximation the real lane must fix up afterwards."""
            cur = copy_reqs_path.read_text(encoding="utf-8")
            try:
                new_text, changes, doc_changes = apply_decided_row_transition(
                    cur, row, decision, decision_url, unformalized_accept=unformalized_accept,
                )
            except ValueError as exc:
                problems.append(str(exc))
                return False
            copy_reqs_path.write_text(new_text, encoding="utf-8")
            row_field_changes.extend(changes)
            document_field_changes.extend(doc_changes)
            return True

        problems = []
        if decision in ("accept", "reject"):
            pass  # the transition is applied ONLY after measured+success re-validation — see below
        elif decision == "defer":
            pass  # the defer effect is recorded ONLY after measured+success re-validation — see below
        elif decision == "narrow_domain":
            pass  # narrowing edit is applied after the copy write — see below
        elif decision == "reformulate":
            pass  # reformulation edit is applied after the copy write — see below

        affected = []
        for r in copy_reqs.get("requirements", []):
            if r.get("id") != row and r.get("id") in (record.get("affected_rows") or []):
                affected.append({"row": r["id"], "status": r.get("status"), "effect": "enumerated by the decision — no silent reclassification applied"})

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
            # measurement isolation: verification always runs in a throwaway copy —
            # verifier build artifacts land there and never contaminate the state copy
            # the mutation proof diffs
            verify_root = Path(tmp) / "verify_copy_mumei"
            shutil.copytree(work / "mumei", verify_root)
            selection_problems = []
            if spec_edit_needed and spec_edit is not None:
                edited_names = sorted(spec_edit.get("spec_files") or [spec_edit.get("spec_file")])
                verify_specs = [verify_root / n for n in edited_names]
            else:
                try:
                    packet_doc = ihd.strict_loads(packet_bytes.decode("utf-8"))
                    selected_specs, selection_problems = fs.select_copied_lane_specs(packet_doc, root=ROOT, lane=lane, spec_files=spec_files)
                except (ValueError, UnicodeDecodeError) as exc:
                    selected_specs = []
                    selection_problems = [f"packet malformed while resolving the copied-lane validation set: {exc}"]
                verify_specs = [verify_root / spec.name for spec in selected_specs]
            if selection_problems:
                revalidation = {
                    "status": "not_established",
                    "reason": "multiple copied-lane .mm files without an exact digest-bound validation artifact set — ambiguity fails closed: " + "; ".join(selection_problems),
                }
            else:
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
                if run_error is not None:
                    revalidation = {"status": "not_established", "reason": f"verifier failed to run: {run_error} — fail closed"}
                elif any(f["verifier_status"] in (None, "unparseable") for f in per_file):
                    revalidation = {"status": "not_established", "reason": "verifier output unparseable — fail closed", "per_file": per_file}
                elif per_file:
                    revalidation = {
                        "status": "measured",
                        "verifier_status": "success" if all(f["verifier_status"] == "success" for f in per_file) else "failed",
                        "per_file": per_file,
                        "note": "re-validation of the exact declared copied-spec artifact set — finite verifier output, never correctness evidence; every declared file must verify for measured success",
                    }
                    if len(per_file) == 1:
                        # consumer-compatible top-level shape (mumei-audit-consumer-pilot#115
                        # re-computes these exact fields as a digest-binding contract):
                        # spec_sha256 is the sha of the verified copied spec bytes after any
                        # edit; spec_unchanged is the byte comparison against the real lane
                        single = per_file[0]
                        revalidation["spec_sha256"] = single["spec_sha256"]
                        revalidation["spec_unchanged"] = single["spec_sha256"] == _sha256((lane_dir / "mumei" / single["spec_file"]).read_bytes())
                    # multi-file: top-level single-file fields are intentionally absent —
                    # a single sha cannot represent multiple edited files honestly; consumers
                    # must read per_file. Never a fabricated aggregate.
        elif decision in ("narrow_domain", "reformulate"):
            revalidation = {"status": "not_established", "reason": "spec edit not applied — re-validation never run over an unapplied or fabricated edit"}

        # unified pass gate: EVERY decided-status transition (accept/reject/narrow/reformulate)
        # is applied only when re-validation is measured AND the verifier succeeded.
        # failure, unparseable output, absent spec, or not-measured re-validation leaves the
        # row open — a decision never closes a row on failed or absent verification.
        requirements_transition_applied = False
        transition_candidate = decision in ("accept", "reject") or (
            decision in ("narrow_domain", "reformulate") and spec_edit is not None
        )
        if transition_candidate:
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                before_status_edit = target.get("status")
                if not _apply_transition():
                    return {"schema": SCHEMA, "status": "not_established", "problems": problems}
                requirements_transition_applied = True
                copy_reqs = json.loads(copy_reqs_path.read_text(encoding="utf-8"))
                target = next((r for r in copy_reqs.get("requirements", []) if r.get("id") == row), None)
                new_status = target["status"]
                # honest wording: "edited spec" only when spec bytes actually changed —
                # confirmatory narrow and accept/reject leave spec bytes untouched
                spec_bytes_changed = any(
                    not f.get("spec_sha256") == _sha256((lane_dir / "mumei" / f["spec_file"]).read_bytes())
                    for f in (revalidation.get("per_file") or [])
                    if f.get("spec_file") and (lane_dir / "mumei" / f["spec_file"]).is_file()
                )
                revalidated_surface = "edited spec" if spec_bytes_changed else "copied spec"
                transition = "accept recorded without formalization" if unformalized_accept else f"status {before_status_edit} -> {new_status}"
                refinement_actions.append(f"{row}: {transition} — {revalidated_surface} re-validated by the real verifier (finite internal-consistency measurement only)")
                for c in row_field_changes:
                    if c["field"] != "status":
                        refinement_actions.append(f"{row}: field {c['field']} updated — {c['reason']}")
                for c in document_field_changes:
                    refinement_actions.append(f"document: field {c['field']} updated — {c['reason']}")
            else:
                refinement_actions.append(
                    f"{row}: re-validation not measured-success (status {revalidation.get('status')!r}, "
                    f"verifier {revalidation.get('verifier_status', revalidation.get('reason', 'not run'))!r}) — "
                    f"row stays {target.get('status')!r}, never closed on failed or absent verification"
                )

        # defer machinery v1: deferral is a decision to POSTPONE — the row bytes are
        # never mutated, the packet is retained open (never consumed/retired/superseded),
        # and the defer effect is recorded only when re-validation measured+success.
        # repeated defers are harmless (no state change) and a future
        # accept/reject/narrow_domain/reformulate on the same packet stays possible.
        defer_evidence = None
        if decision == "defer":
            verifier_ok = (
                revalidation.get("status") == "measured"
                and revalidation.get("verifier_status") == "success"
            )
            if verifier_ok:
                refinement_actions.append(
                    f"{row}: deferred — row stays open, no status change; defer effect recorded after measured successful re-validation"
                )
                defer_established = True
            else:
                refinement_actions.append(
                    f"{row}: re-validation not measured-success (status {revalidation.get('status')!r}, "
                    f"verifier {revalidation.get('verifier_status', revalidation.get('reason', 'not run'))!r}) — "
                    "the defer effect is NOT recorded: without a measured successful re-validation the deferral "
                    "itself is not established decision evidence; the row stays open regardless"
                )
                defer_established = False
            defer_evidence = {
                "established": defer_established,
                "semantics": "decision to postpone — business/domain decision record only, never approval, correctness, adequacy, or semantic-equivalence evidence",
                "packet_disposition": "retained_open",
                "packet_disposition_note": (
                    "the packet is never consumed, retired, or superseded by a defer: the row stays open and a "
                    "future accept/reject/narrow_domain/reformulate decision on the exact same packet bytes remains "
                    "possible; repeated defers are harmless because no lane state changes"
                ),
            }

        # copy-mutation proof for defer: a no-op must never hide a mutation.
        # producer-local pipeline self-check, NOT independent consumer verification —
        # both full digest manifests are pinned in the artifact so a consumer can
        # recompute the same diff and check internal consistency (or re-run the
        # pipeline). classification is pure and name-blind: every pre-existing input
        # file modified or deleted is a mutation with zero exceptions, even if its
        # name matches a verifier build artifact — a lane that tracks such a file as
        # an input sees its modification honestly listed. additions are
        # provenance-neutral because bytes alone cannot establish what generated them.
        after_digests = _state_copy_digests(work)
        allowed_changed = {"requirements.json"} if requirements_transition_applied else set()
        if spec_edit is not None:
            allowed_changed.update(f"mumei/{name}" for name in sorted(spec_edit.get("spec_files") or [spec_edit.get("spec_file")]))
        hidden_mutations = _hidden_copy_mutations(copy_input_digests, after_digests, allowed_changed)
        try:
            after_copy_reqs = json.loads(copy_reqs_path.read_text(encoding="utf-8"))
            hidden_mutations.extend(_requirements_non_target_mutations(input_copy_reqs, after_copy_reqs, row))
        except (OSError, json.JSONDecodeError, ValueError) as exc:
            hidden_mutations.append(f"requirements.json unreadable after copy mutation: {type(exc).__name__}")
        if hidden_mutations:
            return {
                "schema": SCHEMA,
                "status": "not_established",
                "problems": ["hidden post-copy lane mutation — fail closed: " + ", ".join(hidden_mutations)],
            }
        copy_mutation_proof = None
        if decision == "defer":
            classification = _classify_copy_mutations(copy_input_digests, after_digests)
            copy_mutation_proof = {
                **classification,
                "nature": "producer-local pipeline self-check — never independent consumer verification",
                "consumer_recheck": "both full digest manifests are pinned in input_manifest/after_manifest; the diff is recomputable from them, and the pipeline itself is re-runnable from the fixture",
                "input_manifest": copy_input_digests,
                "after_manifest": after_digests,
                "requirements_input_sha256": copy_input_digests.get("requirements.json"),
                "requirements_after_sha256": after_digests.get("requirements.json"),
                "measurement_isolation": "verification ran in a throwaway copy — verifier build artifacts never entered the state copy, so any files_changed/copy_additions entry is a real pipeline anomaly, never measurement noise",
            }

        still_open = sorted(rd.open_row_ids(copy_reqs))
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
            "row_field_changes": row_field_changes,
            "document_field_changes": document_field_changes,
            "cross_row_effects": affected,
            "formalization_gate": {
                "status": formalization_assessment["status"],
                "support": fs.support_evidence_reference(formalization_assessment.get("support")),
                "traceability_sha256": traceability_sha256,
                "consumer_recheck": formalization_recheck,
                "boundary": "validation-chain support is a narrow copied-lane mechanical gate only — never approval, correctness, production acceptance, business adequacy, host equivalence, or semantic-equivalence evidence",
            },
            "defer": defer_evidence,
            "copy_mutation_proof": copy_mutation_proof,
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
