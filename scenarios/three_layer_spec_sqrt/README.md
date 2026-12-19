# Three-Layer Specification: Bounded Integer Square Root

Minimal executable slice of the three-layer specification design. The scenario is deterministic fixture-mode evidence infrastructure, not a speed benchmark and not a verifier proof result.

## Layers

| Layer | Artifact | Role in this slice |
| --- | --- | --- |
| Mathematical ideal | independent JSON specification in `fixtures/mathematical_ideal.json` | Declared floor-integer-square-root postcondition over `0 <= x <= 65535` |
| Executable reference | `src/sqrt_reference.py` | Monotone linear scan, executed only for fixed replay vectors |
| Optimized implementation | `src/sqrt_optimized.py` | Binary search, executed only for the same fixed replay vectors |

The reference-to-optimized relation is explicitly `refinement` but remains `unchecked`: this slice does not independently check the binary-search invariant. The optimized-to-ideal relation is a `checked` `observation` over fixed vectors only; that scoped observation is not a refinement edge or full-domain evidence.

## Machine-readable boundaries

`fixtures/manifest.json` fixes:

- artifact identity and entrypoints for all three layers;
- the bounded integer input domain;
- exact tolerance (`absolute = 0`, `relative = 0`);
- absence of nondeterministic input generation;
- iteration/time resource boundaries;
- failure modes for rejection, postcondition violation, resource exhaustion, nontermination, proof failure/vacuity, unsupported relations, and outside-profile claims.

The generated `three_layer_spec_sqrt.json` report uses `mumei-demo.three-layer-spec-scenario/v1`. Finite execution rows are marked `finite_execution_observation`; they are not deductive proof. Resource boundaries are declared and labeled `assumed`; this v1 runner does not claim enforced sandboxing, full-domain termination, or progress.

The generic harness `Proof Density` display is step-pass density for this adapter-level control scenario. It is not a correctness, termination, progress, or proof claim; the machine-readable assurance matrix is the authoritative claim vocabulary.

## Negative controls

The manifest carries four controls:

| Control | Expected outcome |
| --- | --- |
| `optimized_finite_success_overpromotion` | reject finite optimized success as mathematical-ideal full-domain proof |
| `proof_success_profile_escape_fail_closed` | fail closed when a passed bounded-profile proof is generalized despite an in-domain outside-profile postcondition violation |
| `unsupported_reference_relation_fail_closed` | fail closed when the reference-to-optimized relation is unsupported |
| `outside_profile_reference_relation_fail_closed` | fail closed when the relation is outside the checked profile |

## Reviewer comprehension and semantic-gap controls

The runner applies `scenarios/semantic_gap_controls/fixtures/reviewer_comprehension_rubric.json` to the generated report. It also digest-links `scenarios/semantic_gap_controls/fixtures/controls.json` so readers can connect this slice to the adapter-level semantic-gap detection surfaces without treating either report as verifier correctness evidence.

| Step | What it does | What it does not do |
| --- | --- | --- |
| `three_layer_spec_sqrt` | Executes committed reference/optimized artifacts on fixed vectors, checks the ideal postcondition for those observations, and evaluates fail-closed negative controls | Does not prove full-domain correctness, termination, semantic equivalence, compiler correctness, or refinement of the optimized implementation |

Fixture JSON is data. No fixture counterexample or free text is executed; only the committed implementation artifacts named by the manifest are executed for fixed vectors.
