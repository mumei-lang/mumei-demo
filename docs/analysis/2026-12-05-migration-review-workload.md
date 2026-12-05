# Migration review workload — quantification framework and bounding design

Date: 2026-12-05. Analysis only — no implementation. Round-2 is CLOSED;
published report numbers were used for calibration. Follows gap **G2** of
`docs/analysis/2026-12-05-migration-golden-path-gap-analysis.md`: migration
review workload is currently unbounded for real codebases.

Nothing here is a claim of correctness, adequacy, approval, or semantic
equivalence. Effort estimates are uncalibrated models, not measurements of
human reviewer time — no human review timing has ever been measured in this
program.

## 1. The workload question

`templates/payment-ledger-starter/MIGRATION_REVIEW.md` is a per-candidate
manual runbook (204 lines). It scales linearly in candidates with no
batching, ordering, or effort model. The question this analysis quantifies:
**which bytes of the evidence surface genuinely require human judgment, and
which are machine-verifiable work currently assigned to humans?**

## 2. Measured evidence volumes (calibration data)

All numbers measured on the round-2 generation workspace
(`generation-role-G` output, tarball sha256 `e4007284…` per the round-2
reporting chain) or taken verbatim from the published round-2 measurement
report (`2026-12-05-iteration2-round2-measurement-report.md`). Round-1
figures from its workspace where cited.

### Generation-side volumes (round-2, 29 rows)

| artifact class | files | bytes | per-unit |
|---|---|---|---|
| benchmark input (216 cases) | 1 | 187,873 | ~870 bytes/case metadata |
| generation prompts | 29 | 84,955 | ~2.9 KB/row |
| model drafts (adopted only) | 20 | 6,583 | ~330 bytes/row |
| candidate contract JSON (adopted) | 20 in 10 defect dirs | 10,783 | **~540 bytes/candidate** |
| refusals.json + manifest + evidence/policy/freeze-handoff | 5 | ~24 KB | — |
| total generation workspace | 75 | 471,174 | — |

Round-1 workspace total: 419,497 bytes — same order, consistent shape.

### Bundle-side volumes

- Corrected round-2 evidence bundle: **143 files** (published report figure,
  tarball sha256 `8b6ed8b3…`); includes row evidence, candidates, generation
  evidence, freeze/measurement manifests.
- The rehearsal (synthetic-shaped) bundle: 814,716 bytes / 169 files, of
  which iteration-2 row evidence 218 KB, generation evidence 158 KB,
  candidates 63 KB — cited for shape only; synthetic rehearsal bytes are not
  real-run volumes.

### Human-decision artifacts already applied in this program

- One decision-application directory (e.g. `proofs/human-decision-application/payment-ledger-p1`):
  ~24 KB across 5+ files, of which the human-authored decision content is a
  small fraction — the remainder is mechanical before/after snapshots,
  retrieval records, and consumed-packet copies.
- Scenario decision packets (`scenarios/real_migration_payment_ledger/decision_packets`):
  ~24 KB total across L3/L5/P6 packet pairs (`.json` + `.md`).

### The review surface per migration candidate

Per MIGRATION_REVIEW.md sections 1–5, a human reviewer handling one
candidate touches:

| item | typical size | machine-verifiable? |
|---|---|---|
| evidence artifact integrity/digest chain | — | **yes — fully** (consumer re-check does this mechanically; round-2 both lanes verified with problems 0) |
| `migration_execution.json` candidate state/blockers | few hundred bytes JSON | partially — parsing is mechanical, blocker interpretation is human |
| host function source | fixture: ~380 bytes/function mean (5 functions in 51-line `payment_ledger.py`) | **no — semantic intent is human-only by design** |
| generated contract text (requires + ensures) | ~200–600 bytes clause text within the ~540-byte candidate JSON | **no — adequacy judgment is the irreducible core** |
| provenance hash recomputation | — | **yes — fully mechanical** (the runbook currently instructs humans to recompute hashes by hand) |
| adoption record authoring | few hundred bytes text | no — decision rationale is human |

## 3. The workload model

Let \(n\) = number of migration candidates. Current runbook cost:

\[ W(n) = n \times (C_{machine} + C_{human}) + C_{fixed} \]

where \(C_{machine}\) is work assignable to machinery (digest verification,
hash recomputation, schema validation, count consistency) and \(C_{human}\)
is the irreducible judgment core (intent correspondence of the contract,
type-mapping decisions, adopt/edit/reject/defer classification). The model
is unbounded because nothing separates or caps the two terms: a real payment
codebase yields \(n\) in the tens-to-hundreds, every candidate paying full
\(C_{machine} + C_{human}\).

Measured calibration points:

- **Iteration-2 scale**: reviewing all 20 adopted round-2 candidates means
  reading ~10.8 KB of contract JSON plus the host specimen functions — small
  enough that measurement-corpus review is not the bottleneck. The bottleneck
  appears at migration scale.
- **Payment fixture scale**: 5 functions, 1 defect — the documented
  ten-minute path. This calibrates \(C_{fixed} + 5 \times C_{human}\) at
  order ten minutes *for a fixture the reviewer already understands*.
- **Real codebase scale**: \(n\) = 50–200 candidate functions is the
  expected range for a payment service of moderate size; at fixture-calibrated
  per-candidate cost this is multiple reviewer-days with zero
  prioritization — the unboundedness gap G2 names.

The model deliberately does not convert bytes to minutes: no reviewer-time
measurement exists, and inventing a conversion factor would be an unearned
precision claim. Byte volumes are the honest measurable proxy; the minutes
calibration is a proposed measurement, not a result.

## 4. Bounding design directions

Ordered by leverage-to-cost; all are proposals, none implemented.

### B1 — Machine-recheck delegation, explicitly scoped (highest leverage)

The consumer re-check already verifies mechanically: digest chains, artifact
self-containment, strict `artifact://` resolution, freeze-plan/policy
binding, row/candidate/report pin consistency, refusal-aware exact
accounting, witness-provenance completeness (round-2: both lanes verified,
problems 0). Yet the runbook still assigns humans hash recomputation and
artifact confirmation as manual steps.

Proposal: partition the review surface into two explicit lists in the
runbook — *machine-verified (do not re-verify by hand; verify the verifier
ran)* vs *human-judgment (no machine verdict exists or ever can)*. The first
list's cost drops to checking one verifier verdict per artifact class; the
second list is where reviewer time goes. This is a documentation/scoping
change with no machinery cost, and it is honest because the consumer
verifier's coverage is itself machine-enumerated.

### B2 — Clause-delta review instead of full-text review

The over-strengthening analysis (`2026-12-05-overstrengthening-analysis.md`)
showed candidates differ from baseline contracts in small clause-level
additions. Reviewing the *delta* — which conjuncts were added, removed, or
altered relative to the baseline or reference shape — is strictly less text
than full review and directly targets the observed failure mode
(out-of-contract invention). Requires a machine-generated clause-level diff
view; the candidate schema (requires/ensures as strings) makes conjunct
splitting mechanical in the common case, with a documented fallback to
full-text review when parsing fails. Honesty boundary: delta review must
never hide the full text; it is an ordering aid, not a replacement.

### B3 — Risk-ordered review queue

Not all candidates carry equal consequence. Ordering proposal:

1. candidates whose contracts *separate* buggy from fixed behavior in
   measurement-like evidence (defect-relevant clauses) — highest value,
   review first;
2. candidates with type-fidelity or heal blockers — known manual-design cost;
3. vacuity-guarded or weak-contract candidates — cheap to defer in batch;
4. trivially small pure functions — batchable with standard checklists.

This is prioritization, not workload reduction — but bounded-effort review
under time pressure degrades gracefully instead of randomly. Requires only
metadata already present in migration execution artifacts.

### B4 — Decision batching with digest-referenced packets

The defer/accept application machinery (P1/P6/P7/L2/L6 applications) already
demonstrates the pattern: the human decision is one explicit judgment; the
application is mechanical, recorded, independently verifiable. Extend to
batches: one decision packet may cover a cohort of same-class candidates by
digest list, with per-candidate exceptions enumerated. This caps the
fixed-cost term \(C_{fixed}\) repetition, which currently multiplies by
candidate count. Boundary: batching must never apply one judgment to
candidates the reviewer did not individually inspect — the batch is an
*application* optimization, and the packet must record per-candidate review
evidence references.

### B5 — Effort measurement before further optimization

No reviewer-minutes data exists anywhere in this program. Proposal: the
first real-consumer full-path execution (gap G6) must log reviewer time per
candidate as first-class friction data — minutes per section of the runbook,
per candidate class. Until then every workload model stays in bytes, and
any future minute-denominated claim without this measurement is an overclaim.

## 5. Consistency with published evidence

- All round-2 distribution numbers (20 measured rows, 9 refusals, cohort
  split) are as published in the round-2 measurement report; this analysis
  uses them only for volume calibration and makes no new outcome claims.
- The machine-verifiability partition in section 2 mirrors exactly the
  consumer re-check coverage list in the round-2 report, including its
  stated unverified surfaces (actor identity, declared timestamps,
  access-log completeness, semantic quality) — the last of which is
  precisely the human core this analysis isolates.
- Nothing here relaxes any honesty boundary: machine delegation applies only
  to mechanically checkable properties, never to adequacy judgment.

## What this analysis does not establish

- No reviewer-time measurements exist; all workload figures are byte volumes.
- The bounding directions are partially implemented as of 2026-12-05: B1 is
  documentation-only (implemented in #655), B2/B3 machinery exists
  (`scripts/generate_migration_review_queue.py` — risk-ordered review queue
  with clause-delta ordering aids) and B5 is a runbook instrumentation
  section; B4 requires machinery that does not exist yet.
- Migration-scale candidate counts (50–200) are estimates, not measurements —
  no real consumer migration has completed the full path.
