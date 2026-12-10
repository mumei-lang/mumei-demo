# Real human-decision application — easter3 R2 (mumei-demo#563/#565)

Date: 2026-12-04. First real qualifying structured human decision applied to a
real migration lane, end-to-end through the retrieval→validation→application
machinery.

## What happened

1. **Retrieval (live, out of CI)**: `scripts/retrieve_decision_event.py`
   fetched https://github.com/mumei-lang/mumei-demo/issues/561#issuecomment-7405836083
   through the read-only GitHub API path and pinned it as a
   `retrieval-recorded` external-event record
   (`proofs/human-decision-application/easter3-r2/external-event.retrieval-recorded.json`).
2. **Offline validation**: the #560 ingestion machinery validated the record
   against the pinned authorized-actor policy (actor `AkiraTamai`), the exact
   packet bytes, and the closed decision vocabulary — status `validated`.
3. **Copied-lane application**: `apply_ingested_decision` produced the exact
   lane diff on a copy: R2 `needs_review` → `formalized`; re-validation of the
   byte-identical spec succeeded (finite verifier output, never correctness
   evidence); readiness diff `before_open_rows=[R2]` → `after_open_rows=[]`.
4. **Real-lane application**: this PR applies that validated diff to the real
   lane as an explicit reviewable commit, regenerates the evidence cascade
   (traceability mirror → reqlinked validation → refinement candidates →
   readiness report → evidence pack re-pinning), retires the consumed packet,
   and updates pre-decision state pins in the test suite.

## What the evidence establishes — and what it does not

- The retrieval record establishes only that at retrieval time the GitHub API
  returned these bytes for this endpoint. It is **producer-declared,
  retrieval-recorded evidence** — never independent verification of the
  external event, never proof of external truth or authority beyond the
  pinned actor policy.
- The decision is a **business/domain decision record**: a human decided to
  formalize R2 as written. It is **never** correctness, adequacy, approval,
  or semantic-equivalence evidence. Approval states in the traceability
  mirror remain uniformly `unreviewed` — decision mirroring never upgrades
  approval.
- Re-validation is a finite verifier output over a byte-identical spec copy —
  never correctness evidence.

## Design events surfacing during application (honestly recorded)

1. **Readiness input scanner correctly rejected** the initial row-level
   `decision_provenance` key: decision-shaped keys never enter readiness
   packaging inputs (laundering guard working as designed). Provenance
   binding lives in the evidence chain instead — the retrieval-recorded
   event artifact binds the exact external URL.
2. **Packet retirement**: the consumed R2 packet was removed from
   `decision_packets/` (bytes preserved in the decision evidence directory).
   Post-decision, the application machinery refuses re-application with
   "decision packet absent" — stronger than open-row checking: a decided row
   can never be silently re-decided.
3. **Evidence cascade regeneration**: requirements digest change cascaded
   through traceability → reqlinked validation → refinement candidates →
   readiness → evidence pack content-identity re-pinning, exactly as #563
   anticipated. The lane is `ready_for_human_review` post-regeneration
   (packaging readiness only, never approval).
4. **Test-suite state migration**: pre-decision state pins (R2 open, packet
   present, vacuity guards) were updated to post-decision reality. Machinery
   regression tests that need an open-row packet surface were converted to
   ymd2ord (R11), the remaining live surface.
5. **Correction (orchestrator review)**: an earlier draft of this section
   recorded trust-report chain staleness (`chain:candidates_pin_validation`
   etc.) as pre-existing on main. That was a measurement error on my part —
   my probe invoked `build_report` with the wrong root (`repo root` instead
   of `scenarios/`), so every input resolved as absent. With the correct
   invocation (`--root scenarios`) all chain edges are `established` on both
   lanes on main and on this branch. No chain staleness exists and none is
   recorded as a defect. The trust-report CLI print path `KeyError:
   'established'` crash DOES reproduce on main — filed separately as
   mumei-demo#568 by the orchestrator, deliberately not mixed into this PR.

## Consumer impact

At application time the vendored decision-evidence surface in
mumei-audit-consumer-pilot remained fixture-only. Since then,
consumer#111 has vendored this real retrieval-recorded chain and validated its
internal/digest consistency with consumer-derived packet binding. consumer#100
stays OPEN — that re-check is internal consistency evidence only, not an
end-to-end applied-lane re-check.

## 2026-12-10 digest-pin remediation

This addendum pins the raw application artifacts already referenced above. It
does not change the historical date, decision, chain, or conclusions in this
report.

| Raw artifact | SHA-256 | Byte length |
|---|---|---:|
| `proofs/human-decision-application/easter3-r2/application.json` | `4cd0820938e922cf0d9c97fa2af95fcdde73fced0dac4220f5d6466a7de24110` | 2344 |
| `proofs/human-decision-application/easter3-r2/external-event.retrieval-recorded.json` | `6531dfa34034f0f3da10afe8d9adaafd3ef0f71ffe94a9755d35c97282319d8b` | 1355 |
| `proofs/human-decision-application/easter3-r2/requirements.after.json` | `0a39aa2dddbc982764f0474aa5f4bf37a1fdc53586d2df37407fd20132bb2e44` | 9574 |
| `proofs/human-decision-application/easter3-r2/decision-packet.consumed.json` | `e1848e39ee97af34c14c449ec3f8b8e8ef04e0548d9810f60793a119a5a3c09c` | 3426 |
| `proofs/human-decision-application/easter3-r2/decision-packet.consumed.md` | `80cb8c7170f26dcf36508aac343924df001d277c9848a2bfb5056432e77d99e5` | 2955 |
