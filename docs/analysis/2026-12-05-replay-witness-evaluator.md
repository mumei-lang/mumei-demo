# Pinned replay-witness evaluator — design analysis (2026-12-05)

Implements the iteration-2 plan freeze doc's "pinned replay-witness evaluator"
slice now that the output-surface blocker is resolved (mumei#1682,
`requires_witness`/`requires_witness_provenance`/`requires_witness_boundary` on
`ensures_unsat`). Machinery-only: **never applied to any real candidate cohort**;
synthetic fixtures + negative-heavy tests only. Candidate
generation/evaluation/known-row tuning untouched; the plan freeze and
iteration-1 measurement report are unmodified.

## Pipeline

1. **Control spec construction** (`build_control_spec`): candidate `requires`
   verbatim + `ensures: false` + trivial body. The control failure is the
   measurement trigger ONLY — it is never promoted to resolution.
2. **Witness extraction** (`extract_control_witness`): verifier `--json` output
   must carry `failure_type == "ensures_unsat"`, a witness, and
   `provenance.complete == true`. Binary missing/unparseable output/absent
   surface (old binary), `requires_unsat`, or any other shape → explicit
   `not_established` — never a skip, and witness absence is never a success
   signal (pinned for the unsat-requires fixture end-to-end).
3. **Independent replay** (`replay_witness_values`): the witness values are
   re-evaluated against the requires expression by a bounded-fragment
   recursive-descent evaluator — never producer trust. Fragment: integer and
   boolean literals, integer-typed and bool-typed parameter identifiers,
   `&&`/`||`/`!`, `==`/`!=`/`<`/`<=`/`>`/`>=`, `+`/`-`/`*`/`/`/`%`,
   parentheses, unary minus. Boolean witnesses surface as exactly
   `"true"`/`"false"` strings (verified against the real binary); any other
   spelling or numeric form is malformed → `unknown`. Boolean values replay
   through the connectives and equality only — arithmetic/comparison on
   booleans is unsupported, and mixed boolean/integer equality is unsupported
   because Python's `True == 1` conflation must never leak into replay
   semantics.
   Division truncates toward zero and modulo is Rust-style remainder, matching
   mumei integer semantics (divergence pinned by negative tests). Everything
   else — `result`, unknown identifiers, non-integer types/values, unsupported
   syntax — is `unknown` fail closed; division by zero in replay is `unknown`.
4. **Verdicts**: replay true → `nonempty_witness_replayed` (requires-region non-emptiness
   scaffolding ONLY); replay false → `witness_inconsistent` (producer witness inconsistent,
   scaffolding collapses); any ambiguity → `unknown`; witness-level failures →
   `not_established`.

## Outcome-blind structure

`evaluate_replay_witness(candidate, mumei_bin, *, plan_digest=None)` — inputs
are candidate bytes, the binary path, and the optional plan digest binding
only. A structural test pins the exact parameter set and the absence of any
file reads in the evaluator body; measurement outcomes/reports are never read.

## Boundary

`nonempty_witness_replayed` is requires-region non-emptiness scaffolding ONLY — never
correctness, adequacy, detection, separation, resolution, or
semantic-equivalence evidence. The exact boundary string is pinned verbatim in
the artifact and by structure test; even the positive verdict reason carries
the non-claim.

## No admission connection — deliberate (review-driven correction)

The first revision mapped this evaluator's verdicts into the iteration-2
admission validator's `retained`/`excluded`/`unknown` vocabulary. That was
**semantic laundering**: admission `retained` means a pinned BASELINE defect
replay witness is inside the candidate-admitted input region, while the
mumei#1682 `requires_witness` is a solver-chosen arbitrary requires-region SAT
witness — replaying it against requires says nothing about baseline witness
retention. The connection was removed entirely and the removal is pinned by
structure test. The verdict vocabulary is deliberately disjoint:
`nonempty_witness_replayed` / `witness_inconsistent` / `unknown` /
`not_established` — the words `retained`/`excluded` never appear as verdicts.

The baseline defect witness retention evaluator is a **separate unimplemented
lane**. This lane is vacuity-control scaffolding only.

Additionally, producer boundary wording is never trusted implicitly: a witness
whose `requires_witness_boundary` is missing or lacks the scaffolding
non-claim shape fails closed as `not_established`.

## Negative-heavy coverage

old-binary surface absence, unparseable/missing verifier, incomplete
provenance, non-raised witness values, tampered witness → witness_inconsistent, unsat
requires end-to-end, unsupported syntax/types/`result`/missing variables,
division-by-zero replay, division/modulo sign semantics, boolean combinators, bool witness positive/malformed/mixed-type fragment pins,
fixture honesty, control-spec shape, outcome-blind structure.

## Unverified remainder

- Bitvector-lowered types (u8/u16/…) replay uses mathematical integer
  semantics; solver lowering for these may differ at width boundaries — the
  fragment accepts the type names but wide-overflow behavior is not
  established. Requires clauses exercising width overflow are outside the
  established fragment.
- Solver timeout/unknown extraction paths are shaped but not reproducible in
  fixture tests (no deterministic way to force solver timeout).
- `struct_defs` are carried into control bytes verbatim but struct-typed
  parameters are outside the replay fragment (types must be integer).
