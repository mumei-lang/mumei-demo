# easter3 validation warning triage (2026-12-03)

Triage for [mumei-demo#518](https://github.com/mumei-lang/mumei-demo/issues/518): the
`postcondition_vacuity` warning surfaced by the contemporaneous spec-validation artifact
(#514/#515). The warning is **not hidden, not tuned away, and not "fixed" by spec editing** —
it is classified and pinned as an honest limitation.

## The warning

`spec_validation_current.json` reports one atom, `easter3_month_day`, at status `warning`:

> vacuous or near-vacuous specification: surviving mutants
> [op-flip:Rem->Div@0, constant:19->1@1, constant:100->1@3, op-flip:Rem->Div@4, op-flip:Sub->Add@7];
> tested 10, killed 5, unanalyzable 0.

## Empirical analysis (consumer-reproducible arithmetic, no verifier needed)

Reimplementing the computus arithmetic and measuring the output-shape contract over the
full contract domain [1583, 4099] (2517 years):

| mutation | years with wrong output vs original | years still conforming to the shape contract |
|---|---|---|
| `% 19` → `/ 19` (g) | 1980 / 2517 | 2517 / 2517 |
| `19 * g` → `1 * g` | 1864 / 2517 | 2517 / 2517 |
| `y / 100` → `y / 1` (c) | 2438 / 2517 | 2517 / 2517 |
| `i - j` → `i + j` (p) | 2138 / 2517 | 2196 / 2517 |

The first three mutations corrupt the computed Easter date in roughly 75–97% of all years
yet **never once** violate the contract across the entire domain. This is not a solver
limitation: no verifier, however strong, can refute these mutants under this contract,
because the contract is satisfied by construction.

## Classification: intentional abstraction — refinement unjustified

The contract is a *shape* contract: `result / 100 ∈ {3, 4}` with day ranges per month.
The final formula structure of the computus — month `3 + (p + 26) / 30` and day
`1 + (p + 27 + (p + 6) / 40) % 31` — produces shape-conforming output for almost any
intermediate value of `p`. The shape guarantee is nearly intrinsic to the formula form,
so arithmetic-corrupting mutants preserve it by construction.

Candidate refinements were evaluated and rejected as unjustified:

1. **Full functional specification** (ensures pinning the correct Easter date): this
   requires re-encoding the complete computus arithmetic in the ensures clause — the
   specification becomes a duplicate of the implementation and loses independent
   evidentiary value. Spec-as-implementation-copy is not a stronger contract; it is the
   same artifact twice.
2. **Sample-year pins** (`year == 2024 => result == 331` style clauses): this is finite
   observation evidence disguised as contract clauses. The lane already carries exactly
   this evidence honestly as `finite_host_observations` — duplicating it inside the
   contract would double-count the same finite evidence and inflate the appearance of
   specification strength.
3. **Mutation-threshold tuning** to make the warning disappear: explicitly forbidden,
   and pointless — the survival is structural, not parametric.

The correct evidence layering already exists in the lane: the shape contract provides
cheap verifier-enforced structure; the exhaustive in-domain concordance sweep and host
observations carry the correctness evidence as *finite observation*, honestly labeled.
The warning is the correct, honest signal that these layers are different — exactly the
separation the evidence matrix exists to keep visible.

## Resolution: documentation-only, warning pinned visible

- No spec edit, no mutation-harness change, no threshold tuning.
- This triage document is the durable record; the warning stays visible in
  `spec_validation_current.json` and in the evidence completeness matrix detail
  (`atom statuses ['warning']`), where tests pin that it is not laundered into `valid`.
- Revisit only if the lane's contract purpose changes (e.g., a decision to specify full
  computus correctness with an independent second implementation as the contract — a
  business decision, out of scope here).
