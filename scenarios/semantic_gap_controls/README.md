# Semantic-Gap Negative Controls

Adapter-level negative controls for the Horizon 1 assurance-evidence surfaces.

This scenario complements `negative_controls_demo`: that scenario uses real verifier mutations and vacuity checks, while this scenario tests whether semantic-gap classes remain representable and machine-discernible in the demo evidence layer before every verifier-side detector exists end to end.

## Controls

| Control | Expected detection surface |
| --- | --- |
| `canonical_surface_diff` | `canonical_contract_diff` |
| `transformation_lowering_mismatch` | `transformation_edge_status` |
| `vacuity_unreachable_cover` | `vacuity_or_cover_reachability` |
| `bounded_profile_escape` | `bounded_profile_boundary` |
| `dependency_freshness_stale` | `dependency_freshness` |
| `resource_exhaustion_no_progress` | `progress_resource_failure` |

## Honesty boundary

The generated `semantic_gap_controls.json` report is control evidence only. It does not claim end-to-end verifier detection, semantic equivalence, deductive correctness, termination, or progress. Lexical contract comparison is not semantic comparison; finite replay is bounded observation; hash equality is freshness or identity evidence only.

Fixture JSON is data. The runner parses it and never executes fixture text.

## Three-layer specification design

The report digest-pins `docs/design/three-layer-specification-scenario.md`, which decomposes the first bounded integer-square-root implementation slice across:

1. mathematical ideal specification;
2. executable reference implementation;
3. optimized implementation.

## Reviewer comprehension

`fixtures/reviewer_comprehension_rubric.json` registers evaluation items for whether a reviewer can correctly distinguish:

- checked, assumed, unchecked, and unsupported claims;
- specification/source/implementation/execution layers;
- partial correctness versus termination/progress;
- trusted checker output versus untrusted agent candidates;
- evidence existence versus freshness.
