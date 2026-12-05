# T2 B4 decision batching — design draft (docs-only, 2026-12-05)

B4 of the T2 reviewer-burden reduction track, following B1 (#655 delegation
partition), B2+B3+B5 (#674 review queue generator, risk ordering, effort
instrumentation). Docs-first per orchestrator instruction: machinery may be
implementable but the design is reviewed before implementation begins.

## Problem statement

The migration review queue (#674) orders findings by risk tier and provides
clause-delta ordering aids, but the reviewer still decides **per row**. Round
evidence across iteration rounds shows reviewer-facing rows cluster into
natural decision units: same-defect run families, same-shape clause deltas,
same-vacuity-outcome groups. Per-row decision-making wastes reviewer time on
re-deriving the same judgment 3× per defect family (runs are generation
variants of one structural situation) — and worse, invites inconsistent
decisions across rows that should share one.

B5 instrumentation data is still thin (orchestrator note), so the batching
design is validated structurally, not calibrated empirically — calibration
lands when B5 data accumulates.

## Design

### Batch formation rules (mechanical, never reviewer-editable)

A batch is a maximal set of queue rows sharing **all** of:

1. defect family (id prefix — runs of one defect are generation variance,
   not independent evidence)
2. clause-delta mode (conjunct-delta / full-text-fallback / absent — the
   review cognitive task differs fundamentally per mode)
3. risk tier (1 blockers / 2 substantive / 3 vacuity-shaped / 4 operational)

Rationale per rule: (1) one structural judgment per defect; (2) mixing
delta modes inside a batch forces mode-switching mid-decision, defeating
the batching gain; (3) risk tier ordering is meaningless if batches
internally mix tiers.

### Batch decision semantics

- The reviewer decides **once per batch** with per-row override explicitly
  available. Default is batch-uniform; overrides are recorded as first-class
  evidence (an override is a signal the batching rule mismatched reality —
  exactly the data B5 instrumentation should capture).
- Batch decision requires reading the **union** of clause deltas in the
  batch, displayed merged: run-variant deltas aligned side-by-side, not
  concatenated. Where run deltas diverge structurally, the batch UI must
  surface the divergence — divergence inside a batch is itself reviewable
  evidence (generation instability on that defect).
- **Batch integrity constraint**: a batch may never span cohorts or
  specimen families even when rules 1–3 coincide vacuously (empty delta
  mode). Fail-closed: the generator rejects batch construction when a
  batch would exceed a declared maximum size (default 3 = run family size).

### What batching must never do

- Never auto-decide: batching groups reviewer attention, never replaces
  judgment. There is no "accept all" fast path — the batch decision is the
  same decision, made once with full evidence.
- Never hide rows: every row remains individually visible and individually
  decidable; the batch is presentation-plus-default, not occlusion.
- Never let batching leak across measurement rounds: queue inputs are
  pinned per round; batch definitions are recomputed per round and
  digested into the queue artifact.

## Machinery shape (implementation preview, not yet built)

- extend `generate_migration_review_queue.py` with a `batches` array in the
  queue artifact (schema minor bump): each batch carries its formation-rule
  key verbatim, member row refs, merged-delta display payload, and a
  divergence flag when run-variant deltas differ structurally
- the runbook (MIGRATION_REVIEW.md) gains a batch-decision section: how to
  record one decision per batch plus overrides, in the same machine-
  ingestible format B5 instrumentation already consumes
- B5 instrumentation: reviewer-time per batch (not per row) becomes the
  primary effort measurement — this is what makes the batching gain
  measurable rather than asserted

## Validation plan (when implemented)

- golden fixture: queue generator output on the existing payment-ledger
  migration fixture — batch count, formation-rule correctness, fail-closed
  on cross-cohort batches
- negative test: hand-edited batch artifact with mixed tiers must be
  rejected by the validator
- the first live use is the next real migration review; B5 before/after
  reviewer-time comparison is the honest effectiveness evidence, and this
  document pre-registers that comparison so the gain cannot be retro-
  asserted
