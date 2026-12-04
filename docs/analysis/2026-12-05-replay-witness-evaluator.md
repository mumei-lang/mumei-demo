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
   recursive-descent evaluator — never producer trust. Fragment: integer
   literals, boolean literals, parameter identifiers, `&&`/`||`/`!`,
   `==`/`!=`/`<`/`<=`/`>`/`>=`, `+`/`-`/`*`/`/`/`%`, parentheses, unary minus.
   Division truncates toward zero and modulo is Rust-style remainder, matching
   mumei integer semantics (divergence pinned by negative tests). Everything
   else — `result`, unknown identifiers, non-integer types/values, unsupported
   syntax — is `unknown` fail closed; division by zero in replay is `unknown`.
4. **Verdicts**: replay true → `retained` (requires-region non-emptiness
   scaffolding ONLY); replay false → `excluded` (producer witness inconsistent,
   scaffolding collapses); any ambiguity → `unknown`; witness-level failures →
   `not_established`.

## Outcome-blind structure

`evaluate_replay_witness(candidate, mumei_bin, *, plan_digest=None)` — inputs
are candidate bytes, the binary path, and the optional plan digest binding
only. A structural test pins the exact parameter set and the absence of any
file reads in the evaluator body; measurement outcomes/reports are never read.

## Boundary

`retained` is requires-region non-emptiness scaffolding ONLY — never
correctness, adequacy, detection, separation, resolution, or
semantic-equivalence evidence. The exact boundary string is pinned verbatim in
the artifact and by structure test; even the retained verdict reason carries
the non-claim.

## Additive admission connection

`admission_witness_diagnostic` derives the `(witness_status, witness_basis)`
pair the existing admission validator records — validator behavior unchanged,
callers opt in; `not_established` maps to `unknown` because the validator
vocabulary has no `not_established` status. No cohort application.

## Negative-heavy coverage (28 tests)

old-binary surface absence, unparseable/missing verifier, incomplete
provenance, non-raised witness values, tampered witness → excluded, unsat
requires end-to-end, unsupported syntax/types/`result`/missing variables,
division-by-zero replay, division/modulo sign semantics, boolean combinators,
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
