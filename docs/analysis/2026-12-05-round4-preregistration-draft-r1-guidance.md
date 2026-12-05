# Round-4 pre-registration DRAFT — R1 guidance revision design (for design review, never execution)

Date: 2026-12-05. **Draft for orchestrator design review before any
pre-registration commitment.** No guidance changed, no measurement designed
to execute yet, no corpus change. Input: #663 (PY06-D01 not_resolved
analysis) revision candidate R1. Nothing here is a claim of correctness,
adequacy, approval, or semantic equivalence.

## 1. The verbatim guidance diff being proposed

Current pinned guidance text (`scripts/generate_iteration2_candidates.py`
STRENGTHENING_PRINCIPLES, verbatim-pinned generation input) — two targeted
edits, everything else byte-identical:

**Edit 1 — first clause, disambiguate the tightening target:**

```diff
- defect-agnostic strengthening principles: tighten underspecified outputs with exact-result equalities;
+ defect-agnostic strengthening principles: tighten underspecified outputs — outputs carrying no constraint, or only range/monotonicity constraints — with exact-result equalities;
```

**Edit 2 — final clause, append the invention-free exactness-completion rule:**

```diff
- apply exact-result equalities only to fields the reference ensures already constrains — for any other field prefer range or inequality constraints, because an exact equality on an unconstrained field is wrong almost everywhere
+ apply exact-result equalities only to fields the reference ensures already constrains — for any other field prefer range or inequality constraints, because an exact equality on an unconstrained field is wrong almost everywhere; when an output field's exact value is expressible using arithmetic already present in the reference ensures, prefer the exact equality over inequality forms — completing a weak inequality into an exact equality re-arranges present arithmetic only and is not invention
```

Both edits implement R1 verbatim from #663: the completion rule is
**invention-free by construction** (licenses only re-arrangement of
arithmetic already present in the reference text) and is phrased as
permission-with-direction ("prefer … when expressible"), never a mandate —
the honesty-trap interaction (#628) requires the refusal option to stay
cheaper than invention.

## 2. Why the regression-risk import is predicted absent — and how that prediction is measured, not asserted

The two round-3 regression rows (SOL03-D08/run3, RS03-D02/run1) are the
invention family: identifiers/cross-field constraints absent from the
reference. The completion rule licenses only re-arrangement of present
arithmetic — structurally disjoint. **This is a structural argument, not a
measurement** — the pre-registration must treat regression-rate invariance
as a falsifiable prediction (section 4, metric M2), never as a premise.

## 3. Comparability with round-3 — layered probe design

A guidance change is a measurement-design change; naive round-3↔round-4
outcome comparison breaks because the treatment differs. The layered probe
design preserves comparability at three levels:

**Layer 0 — invariant mechanical metrics (guidance-agnostic).** The
copy-rate metric (M4 below) is computed mechanically over candidate bytes
in both rounds — comparison is valid regardless of guidance because the
metric is a byte-property, not an outcome classification. Round-3 baseline:
PY06-D01 3/3 copy-shaped (verified byte equality in #663).

**Layer 1 — overlapping-corpus control rows.** Round-4's corpus includes
rows measured in round-3 under the old guidance. Their round-4 outcomes are
NOT directly comparable as measurements (treatment changed), but they ARE
the control arm for the regression-rate and refusal-distribution
comparisons (M2/M3): the comparison is exactly "same rows, different
guidance" — which is the experiment, not a confound. What must NOT be done:
comparing round-4 resolution rates to round-3 resolution rates as if they
were the same measurement. The pre-registration must state this boundary
explicitly.

**Layer 2 — new-specimen rows (PY07-D01, PY08-D01, TS04-D01).** No prior
rounds exist — no comparability constraint at all. TS04-D01 is a
versioned row (renamed from the interim authoring labels TS03-D09v2/TS03-D11:
the multiplicative revision of ts-03-invoice-cli TS03-D09 was extracted into
the measurement-only specimen ts-04-invoice-discount, because coupling it
into the audited ts-03 specimen cascades into audit-arm raw-evidence
staleness — measurement rows never mix into audit-scoreboard specimens):
TS03-D09's round-1/2/3 outcomes are immutable vendored
facts; the revision measures the re-expressed shape under whichever
guidance round-4 pre-registers. PY06-D01 rows are the R1 target rows —
the exact rows where completion behavior is the measurement target.

**Optional Layer 1.5 — dual-guidance probe arm (cost-honest alternative).**
Running a small control subset under BOTH guidance versions in round-4
would give direct within-round comparability at double generation cost for
the subset. **Not recommended**: it doubles blind-generation spend for
information the control-row comparison already provides, and a two-arm
design complicates the refusal-aware exact accounting. Recorded as the
rejected alternative with reasoning.

## 4. Pre-registered measurement metrics (from #663 section 4, verbatim-intent)

- **M1 target behavior**: does R1-revised guidance produce exactness
  completion on PY06-D01 rows at any rate? Specifically: does any PY06-D01
  run's candidate ensures contain the conservation equality
  `result.operating + result.merchant + result.fees == operating + merchant + fees`
  (or a byte-different but arithmetic-equal re-arrangement)? Classification
  outcomes (resolution/not_resolved) remain the decision-table's —
  completion presence is a mechanical byte-property measured independently.
- **M2 regression-rate invariance (falsifiable prediction)**: regression
  count on overlapping correct-behavior rows must not increase versus
  round-3's 2 (SOL03-D08/run3, RS03-D02/run1). Any increase falsifies the
  structural argument of R1 and triggers the R3 fallback reading.
- **M3 refusal-distribution control (honesty-trap)**: refusal count must
  not decrease below round-3's 6. A decrease is evidence of pressure
  conversion (refusals becoming forced contracts) — strictly worse
  evidence, and itself a negative outcome of the revision.
- **M4 copy-rate baseline**: fraction of candidate ensures byte-identical
  or parenthesization-copies of the reference metadata ensures, corpus-wide.
  Mechanical, cheap, guidance-agnostic. Round-3 baseline must be computed
  from `evidence/iteration2/round3/` bytes at pre-registration time and
  recorded verbatim in the commitment.

## 5. Mandatory pre-registration caveats

1. **Measured-unknown declaration**: the honesty-trap interaction —
   whether completion direction converts refusals into forced contracts —
   is explicitly a measured-unknown, never a predicted-absent.
2. **Stop condition**: if M2 falsifies (any regression increase), the
   guidance revision is reverted for subsequent rounds and the R3
   (do-nothing) reading becomes the recorded interpretation. The revert is
   a guidance decision for round-5, never mid-round — mid-round guidance
   changes are forbidden absolutely.
3. **R2 (worked exemplar) is NOT proposed for round-4**: injection-surface
   audit cost plus over-strengthening generalization risk. Recorded as the
   deferred alternative.
4. **Blind integrity**: the guidance text is a generation-input allowlist
   item; the revision diff above is derived from #663 (outcome analysis)
   and that derivation is exactly why it must be pre-registered before any
   round-4 generation begins — the measurement-design change is
   outcome-informed and that fact is recorded, never hidden.
5. **Comparability boundary**: round-4 resolution rates are never
   comparable to round-3 resolution rates as the same measurement; the
   valid comparisons are exactly M1–M4 as defined.

## 6. Open questions for design review

1. Edit 2 appends a long clause — is a separate numbered principle
   preferable for prompt salience? (Placing the completion rule adjacent
   to the anti-exactness warning maximizes disambiguation, which is the
   mechanism target; a distant placement risks the warning dominating.)
2. Should M4's byte-equality definition include whitespace-normalized
   equality, or strictly byte-identical plus parenthesization? Proposal:
   three tiers verbatim — byte-identical / whitespace-or-paren-normalized
   copy / other — all mechanical.
3. PY06-D01 rows run under round-4: identical requires/ensures phrasing
   variations as round-3 (they are vendored benchmark rows — unchanged by
   design). Confirm no re-phrasing is intended.
