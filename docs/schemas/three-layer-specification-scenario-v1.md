# Canonical layout spec — three-layer specification scenario family v1

Status: canonical. Registry-bound in `schemas/registry.json` for:

- `mumei-demo.three-layer-spec-scenario-fixture/v1`
- `mumei-demo.three-layer-spec-ideal/v1`
- `mumei-demo.three-layer-spec-scenario/v1`

## 1. Artifact identity

This family defines the minimal bounded integer-square-root implementation slice of the three-layer specification scenario. It connects:

1. a mathematical ideal specification;
2. an executable reference implementation;
3. an optimized implementation.

The generated report is deterministic adapter-level evidence infrastructure. It is not verifier output, not a proof object, not a semantic-equivalence proof, not a termination proof, not a progress proof, and not a benchmark claim.

## 2. Fixture manifest layout

`mumei-demo.three-layer-spec-scenario-fixture/v1` has exactly these top-level keys:

- `schema_version` — exact schema string;
- `topic` — `bounded_integer_square_root`;
- `input_domain` — bounded integer domain object;
- `tolerance` — exact tolerance object;
- `nondeterminism` — deterministic input-generation declaration;
- `resource_boundary` — machine-readable iteration/time boundaries;
- `failure_modes` — exact v1 failure-mode vocabulary;
- `mathematical_ideal` — closed reference to the independent mathematical specification artifact;
- `implementations` — reference and optimized implementation artifact declarations;
- `relations` — explicit cross-layer relation declarations;
- `execution_vectors` — fixed input vectors;
- `negative_controls` — overpromotion, bounded-profile escape, and relation-status controls.

Unsupported fields, duplicate JSON object keys, duplicate identifiers, malformed paths, symlink path components, non-integer inputs, nondeterministic generation, non-exact tolerance, and domain/outcome mismatches fail closed.

### Domain, tolerance, nondeterminism, resources, and failure modes

The v1 input domain is the inclusive integer range `0 <= x <= 65535` for variable `x`. The tolerance is exact: absolute `0` and relative `0`. The first slice has `nondeterminism.status = none`, fixed replay vectors, and no seeds.

`resource_boundary.reference_max_iterations`, `resource_boundary.optimized_max_iterations`, and `resource_boundary.execution_timeout_ms` are positive integers. They are declared boundaries for review and consumer recheck. This schema does not claim that the runner proves worst-case resource use.

The exact v1 failure modes are:

- `outside_domain_rejection`
- `postcondition_violation`
- `resource_exhaustion`
- `nontermination`
- `proof_failure`
- `proof_vacuity`
- `unsupported_relation`
- `outside_profile`

### Layer and relation entries

The mathematical ideal is an independent JSON artifact at `fixtures/mathematical_ideal.json`, digest-pinned by raw bytes in the report. `mumei-demo.three-layer-spec-ideal/v1` carries the exact floor-integer-square-root postcondition fields and rejection boundary. The executable reference and optimized implementation entries name strict scenario-relative Python module paths and callable entrypoints. In v1 those bindings are closed exactly to `src/sqrt_reference.py`/`sqrt_reference` and `src/sqrt_optimized.py`/`sqrt_optimized`. Only those two closed implementation artifact bindings are executed. Fixture JSON and counterexample-like free text are data and are never executed.

Relations use one of `refinement`, `conservative_approximation`, or `observation`, and one of the assurance states `checked`, `assumed`, `unchecked`, or `unsupported`. The first slice requires the named relations `ideal_to_reference`, `reference_to_optimized`, and `optimized_to_ideal_observation` so readers do not infer an implicit cross-layer transfer. The runner recomputes `optimized_to_ideal_observation` from actual fixed-vector observations and downgrades it to `unchecked` with `checked_scope = none` when any observation violates the fixture. A scoped `checked` observation applies only inside its explicit finite replay scope; it is not a refinement edge and cannot transfer correctness across layers or to the full domain.

### Execution vectors and negative controls

Every execution vector carries a unique `id`, input object with integer `x`, and expected outcome `normal_termination` or `input_rejected`. The expected outcome must agree with the declared domain. At least one in-domain and one out-of-domain vector are required.

The v1 negative controls are:

- `optimized_finite_success_overpromotion` — finite optimized success must be rejected as mathematical-ideal full-domain proof unless an independently checked edge covers that exact scope;
- `proof_success_profile_escape_fail_closed` — a passed bounded-profile proof must fail closed when generalized despite an in-domain outside-profile postcondition violation;
- `unsupported_reference_relation_fail_closed` — an unsupported reference-to-optimized relation must fail closed;
- `outside_profile_reference_relation_fail_closed` — an outside-profile reference-to-optimized relation must fail closed.

## 3. Report layout

`mumei-demo.three-layer-spec-scenario/v1` has top-level keys:

- `schema_version` — exact schema string;
- `boundary` — adapter-level honesty boundary;
- `topic`;
- `fixture_manifest` — path, schema, and raw-byte sha256 digest of the input fixture manifest;
- `input_domain`;
- `tolerance`;
- `nondeterminism`;
- `resource_boundary`;
- `failure_modes`;
- `layers` — the three layer entries with artifact identities, per-layer domain/tolerance/nondeterminism/resource/failure-mode contracts, and assurance labels;
- `relations` — explicit relation entries, with the finite observation relation recomputed from actual observations;
- `observations` — per-layer fixed-vector execution observations;
- `negative_controls` — control decisions and evidence;
- `assurance_matrix` — checked/assumed/unchecked/unsupported claim matrix;
- `summary` — counts for observations, negative controls, overpromotions, unsupported acceptances, and checked full-domain proof claims;
- `reviewer_comprehension` — applied rubric dimensions and digest;
- `semantic_gap_control_connection` — semantic-gap control manifest digest link.

Every observation has `evidence_class = finite_execution_observation`. `consistent` means only that the observed fixed-vector behavior agreed with the fixture and ideal postcondition check. It is not correctness evidence beyond that finite profile.

## 4. Assurance semantics

The assurance vocabulary is closed:

- `checked`: a deterministic checker accepted the exact claim at the stated layer and bounded scope;
- `assumed`: the claim is an explicit premise;
- `unchecked`: the claim is meaningful but no current evidence establishes it;
- `unsupported`: the evidence basis cannot honestly carry the claim.

Finite execution, process exit status, hash equality, benchmark success, and agent-generated text are not deductive proof. Artifact digests establish byte identity for consumer recheck, not future freshness or correctness. A successful reference implementation does not transfer correctness to the optimized implementation without a checked refinement edge.

## 5. Reviewer-comprehension application

The report applies `mumei-demo.reviewer-comprehension-rubric/v1` by digest and supplies scenario-specific answers for each rubric dimension. This is reviewer-comprehension scaffolding, not machine approval.

## 6. Semantic-gap control connection

The report digest-links `mumei-demo.semantic-gap-control-manifest/v1` and lists the control suite's declared detection surfaces. This connection preserves negative-control coverage across evidence-format changes. It does not claim end-to-end verifier detection.

## 7. Binding and versioning notes

v1 is the first version. Widening claim scope, adding proof-bearing statuses, executing fixture text, or weakening fail-closed negative controls requires a schema review and versioned change.

### Changelog

- 2026-12-20: initial canonical spec
