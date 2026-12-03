# easter3 validation warning triage (2026-12-03)

Triage for [mumei-demo#518](https://github.com/mumei-lang/mumei-demo/issues/518): the
`postcondition_vacuity` warning surfaced by the contemporaneous spec-validation artifact
(#514/#515). The warning is **not hidden, not tuned away, and not "fixed" by spec editing** —
each surviving mutant is individually classified, and the warning is pinned as an honest limitation.

## The warning

`spec_validation_current.json` reports one atom, `easter3_month_day`, at status `warning`:

> vacuous or near-vacuous specification: surviving mutants
> [op-flip:Rem->Div@0, constant:19->1@1, constant:100->1@3, op-flip:Rem->Div@4, op-flip:Sub->Add@7];
> tested 10, killed 5, unanalyzable 0.

## Measurement method (consumer-reproducible, no verifier needed)

The computus arithmetic was reimplemented with **truncated** division/modulo semantics
(matching mumei exactly — floored host division is a different semantics and gives different
survival verdicts, which is itself evidence that the R4 division-coincidence boundary matters).
Every mutation was applied at **every candidate site** and measured over the full contract
domain [1583, 4099] (2517 years): output difference vs the original, and conformance to the
shape contract. The mumei mutant site index `@N` is an AST-traversal position, not a textual
occurrence; where the index is ambiguous we measure all candidate sites and report which are
survival-consistent — the classification below is robust to that ambiguity.

Model validation: the `j % 7` flip violates the shape contract in **100%** of years, so the
verifier must kill it — and it is indeed absent from the survivor list. The measurement model
agrees with the verifier's actual survivor set.

## Per-mutant classification (all five survivors)

| survivor | candidate site(s) | years with wrong output | years shape-conforming | classification |
|---|---|---|---|---|
| op-flip:Rem->Div@0 | `g = y % 19` | 1975 / 2517 | 2517 / 2517 | shape-intrinsic survival |
| constant:19->1@1 | `19 * g` → `1 * g` | 1864 / 2517 | 2517 / 2517 | shape-intrinsic survival |
| constant:100->1@3 | `c = y / 100` → `y / 1` | 2438 / 2517 | 2517 / 2517 | shape-intrinsic survival |
| op-flip:Rem->Div@4 | `h = (...) % 30` (only other always-conforming `%` site) | 1957 / 2517 | 2517 / 2517 | shape-intrinsic survival |
| op-flip:Sub->Add@7 | survival-consistent sites: `c - c/4` (wrong in 2517y) or `2 - c` (wrong in 2217y); `i - j` is **ruled out** — it violates shape in 321y and would be killed | ≥ 2217 / 2517 | 2517 / 2517 | shape-intrinsic survival |

Additional findings from the full-candidate measurement:

- **Equivalent mutant discovered**: the `d % 31` flip differs from the original in **0 of 2517
  years** — behaviorally equivalent across the entire domain. Equivalent mutants inflate survival counts in any mutation analysis and are a
  measurement artifact, not contract weakness; this one is now documented.
- Ruled-out candidates cross-checked: `i - j` → `i + j` violates shape in 321 years (would
  be killed), `21 - g` in 12 years, `h - (h/28)(...)` in 23 years — all consistent with
  their absence from the survivor list, further validating the measurement model.

**Structural verdict for all five survivors**: mutations that corrupt the computed Easter
date in 74–100% of all years never once violate the contract across the entire domain.
This is not a solver limitation: no verifier, however strong, can refute them under this
contract, because the shape guarantee — month `3 + (p + 26) / 30` ∈ {3, 4}, day ranges —
is nearly intrinsic to the computus formula structure. Arithmetic-corrupting mutants
satisfy the shape by construction.

## Classification: intentional abstraction — refinement unjustified

Candidate refinements were evaluated and rejected as unjustified:

1. **Full functional specification** (ensures pinning the correct Easter date): this is
   *not* inherently valueless — for a mathematical algorithm a correct specification can
   legitimately be isomorphic to the implementation, and its evidentiary value comes from
   external reference, reviewed provenance, and combination with finite observation, not
   from structural difference alone. The reason it is not done **here** is narrower and
   honest: this lane deliberately scopes itself to the shape contract plus exhaustive
   finite observation as its intentional abstraction, and moving to an exact functional
   contract is a separate externally reviewed refinement decision — requiring provenance
   review and approval that do not currently exist. It must not be done merely to make
   this warning disappear.
2. **Sample-year pins** (`year == 2024 => result == 331` style clauses): finite observation
   evidence disguised as contract clauses. The lane already carries exactly this evidence
   honestly as `finite_host_observations` — duplicating it inside the contract would
   double-count the same finite evidence and inflate the appearance of specification strength.
3. **Mutation-threshold tuning** to make the warning disappear: explicitly forbidden, and
   pointless — the survival is structural, not parametric.

The correct evidence layering already exists in the lane: the shape contract provides cheap
verifier-enforced structure; the exhaustive in-domain concordance sweep and host observations
carry the correctness evidence as *finite observation*, honestly labeled. The warning is the
correct, honest signal that these layers are different — exactly the separation the evidence
matrix exists to keep visible.

## Resolution: documentation-only, warning pinned visible

- No spec edit, no mutation-harness change, no threshold tuning.
- This triage document is the durable record; the warning stays visible in
  `spec_validation_current.json` and in the evidence completeness matrix detail
  (`atom statuses ['warning']`), where tests pin that it is not laundered into `valid`.
- Revisit only through an externally reviewed refinement decision — exact functional
  contract specification requires provenance review and approval that do not currently
  exist in this lane, and must never be undertaken to silence the warning.
