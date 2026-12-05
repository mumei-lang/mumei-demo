# Round-5 preparation design — R2 exemplar decision and pre-registration draft (2026-12-05)

Design document only — no execution. Round-5 execution is explicitly not
authorized yet; this document exists so that the pre-registration content is
reviewed before any commitment ordering begins. Everything here inherits the
evidence boundaries of the round-4 report.

## Inputs from round-4 (verbatim anchors)

1. M4 copy-rate analysis: resolution is exactly anti-correlated with
   copy-shape. Every copy-shaped FA-row candidate failed to resolve; every
   resolved row was non-copy. The residual failure mode is **regurgitation
   of the memorized baseline contract**, not reasoning depth.
2. PY06-D01: 2/3 resolution under R1 — the specimen is within model
   capability; the unresolved run was a byte-identical copy.
3. TS04-D01 0/3 and TS03-D09 not_established 3/3 — structural-vacancy and
   multi-line-requires specimens remain outside candidate capability or
   pipeline reach. These are separate failure modes from regurgitation and
   are not R2 targets.
4. M4 baseline on overlapping rows: copy regime is sticky (5 stable copy
   rows) but not immovable (PY06-D01 transitions).

## The R2 exemplar question

Should round-5 guidance include a worked exemplar of non-copy strengthening
(e.g., an anonymized conservation-equality strengthening example)?

### For

- The residual failure is an attractor problem: the model's most-available
  completion is the memorized baseline. An exemplar demonstrating the
  *shape* of strengthening (add the missing equality; do not restate the
  baseline) directly competes with the attractor inside the context window.
- Iteration-2 machinery already supports guidance revisions under
  pre-registration ordering (R1 validated the process end-to-end).

### Against — the pre-registered blind-spot, now with evidence weight

- **Exemplars can themselves become copy targets.** M4 already shows the
  model regurgitates memorized text byte-identically. An exemplar in the
  prompt is strictly more available than training-data memory. If the model
  copies the exemplar's strengthening pattern regardless of specimen
  semantics, M4-style measurement confounds: candidates could become
  exemplar-shaped rather than baseline-shaped or specimen-shaped. Round-4
  established that copy-shape is measurable only because the copy source is
  known (benchmark baseline). Exemplar-copy would need a new measurement
  tier (exemplar-shaped) or the instrument degrades.
- Risk of teaching-to-the-test: if the exemplar is a conservation equality
  and PY06-D01 is in the corpus, resolution on PY06-D01 becomes
  exemplar-recall evidence, not strengthening-capability evidence.

### Recommendation (recommended option per standing instruction)

**Adopt R2 with three guarding design elements**:

1. **Exemplar foreignness**: the exemplar specimen must be disjoint from
   every corpus specimen domain — not payment/conservation-shaped. A
   shape-only exemplar (e.g., a buffer-bounds strengthening) demonstrates
   the strengthening act without supplying copyable specimen semantics.
2. **Exemplar-shaped measurement tier**: extend the M4 machinery with a
   third comparison target (the exemplar text). Round-5 measurement must
   report baseline-copy-shaped, exemplar-copy-shaped, and other as separate
   tiers, or the R2 effect is confounded by construction.
3. **Holdout preservation**: at least one FA specimen family must remain
   measurably distant from the exemplar shape, so that
   exemplar-independent strengthening remains observable. TS04-D01 already
   occupies this position structurally.

If the orchestrator judges the measurement-confound risk dominant, the
fallback is R2-variant-without-exemplar (strengthening instruction refined
by the round-4 evidence but no worked example) — strictly weaker as an
intervention but measurement-clean.

## Round-5 pre-registration draft (skeleton — to be finalized before commitment 0)

1. **Corpus**: unchanged from round-4 (228 cases / 41 rows) unless a new
   specimen chain completes first — corpus stability maximizes round-over-round
   comparability, and the R2 question does not require new specimens.
2. **Guidance diff**: R2 edit verbatim (old/new digests), commitment posted
   before machinery merge exactly as round-4.
3. **Metrics**: M1–M4 unchanged, plus M5 (exemplar-copy-shaped rate) new
   for round-5. Falsifiable predictions:
   - M4 baseline-copy rate on overlapping rows decreases vs round-4 (8/20)
     *without* M5 rising above noise level — if M5 rises instead, the
     intervention is copy-source substitution, not strengthening learning.
   - PY06-D01 resolution does not count as evidence if the candidate is
     exemplar-shaped (foreignness should prevent exemplar applicability —
     this prediction tests the foreignness design itself).
4. **Stop conditions**: unchanged (blind integrity, no mid-round guidance
   changes, outcome-independent machinery only).
5. **Open design questions for orchestrator review**:
   - exemplar specimen selection (must be authored or selected from outside
     the corpus — authoring cost vs reuse of an existing foreign specimen)
   - whether R2 applies to all generation or a split-cohort design
     (half exemplar / half control within the round). Split-cohort doubles
     measurement power but halves per-arm rows (3 runs per defect — too
     thin to split). Recommendation: no split; rely on round-over-round
     comparison with the transition-table method validated in round-4.
