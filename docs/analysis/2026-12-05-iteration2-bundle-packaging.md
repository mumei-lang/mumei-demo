# Iteration-2 bundle packaging — design, reference conventions, trust assumptions

Date: 2026-12-05. Implementation: `scripts/package_iteration2_bundle.py` (producer-side machinery).
Packaging is byte aggregation only — it never creates evidence, never repairs measurement
shapes, and never inspects outcomes.

## What the packager does

The packager collects executor outputs, candidate workspace bytes, and generation evidence
into a bundle directory and emits `PINNED_SOURCE.json` in the exact v1 shape the independent
consumer re-check (`mumei-audit-consumer-pilot`) expects:

- exactly one `plan` role entry (frozen plan v2 bytes, verbatim)
- 0–4 `report` role entries (cohort reports as the executor wrote them)
- 0–1 `measurement_manifest` role entry
- 0+ `invalidation_record` role entries
- `artifact` role entries with `reference` keys: candidate artifacts, candidate manifest,
  policy document, iteration-1 baseline artifact, generated vacuity/retention/row-evidence,
  invalidation trigger evidence, generation evidence package and workspace bytes

## Outcome-blindness

The packager copies bytes, measures digests, and applies the deterministic reference/path
mapping. It never parses report rows, never reads classifications, never inspects verifier
outcomes, and never selects content by judgment. Structural test: mutating report row content
does not change packaging behavior. This is what permits the measurement actor (M) to also
package — packaging adds no new observation over what M already produced. Generation (G) must
never package (it would touch measurement outputs); the consumer (C) must never package (it
would choose what it later verifies).

## Reference/path convention (pinned)

- `artifact://<path>` references resolve to `<path>` inside the bundle root, byte-for-byte
  the same convention as executor input resolution. Generated artifacts
  (`artifact://iteration2/vacuity|retention|row-evidence/<id>/run<N>`) are packaged at the
  matching `iteration2/...` paths. Candidate artifacts keep their candidate-manifest
  references verbatim at the matching `candidates/<id>/run<N>` paths.
- Generation workspace bytes are packaged at their exact workspace-relative paths at the
  bundle root — no prefix, no namespace rewrite — so generation evidence `workspace_manifest`
  entries cross-check against bundle paths without translation. Identical bytes at an identical
  path dedupe into a single entry; a path collision with differing bytes fails closed.
- The candidate manifest artifact is packaged at its reference-derived path: an
  `artifact://candidates/manifest.json` reference means bundle path `candidates/manifest.json`,
  so a generation-runner workspace copy of the same bytes at the same path dedupes into one
  entry. Non-prefixed manifest references fall back to the deterministic `candidate-manifest`
  path. A workspace copy of the evidence package itself (`evidence.json`) is skipped — the
  canonical copy is packaged once.
- Non-`artifact://` references (the iteration-1 baseline binding reference, e.g.
  `proofs/replacement_recheck/measurement_report.json`) are preserved verbatim as artifact
  references while bytes live at a deterministic bundle path (`iteration1.json`). Consumer
  resolution is by reference string equality, never by path shape.
- `PINNED_SOURCE.json` files entries are sorted by path for byte-deterministic output.

## Abort and completed shapes

The packager never repairs. A completed measurement packages with one measurement manifest,
four reports, and no invalidation records. An aborted measurement packages with invalidation
record(s), preserved cohort reports, no completion manifest, and missing cohort reports
simply absent. Wholesale demotion judgment belongs to the consumer; the packager's job ends
at byte-faithful aggregation.

## Completeness — incomplete bundles are never issued

The packager mechanically extracts the required reference set — measurement manifest
access-log references (with declared digests), invalidation record evidence references,
candidate manifest entry references, the policy pin, iteration-1 binding references — and
verifies every one is packaged under its exact reference before writing anything. Any gap
(missing candidate bytes, missing policy bytes, unrecognized executor output files, multiple
distinct iteration-1 binding references, path collisions) yields status `incomplete` and no
`PINNED_SOURCE.json`. This is structural reference-set validation, never outcome
interpretation. Digest agreement is enforced for measurement-time declarations (access log,
invalidation evidence, policy pin); freeze-time pins (candidate manifest entries) are
existence-only because in an aborted measurement the divergence between pin and packaged
bytes IS the invalidation evidence.

## Digest chain coherence preconditions (tested)

For the consumer's strict resolution to pass, the bundle must satisfy: every measurement
manifest access-log reference resolves to a bundle artifact entry whose bytes recompute to
the logged digest; every report row `candidate_artifact`/`evidence_artifacts` reference
resolves with matching digest; the invalidation record `evidence_reference` resolves with
matching digest. These are packaging invariants enforced by test, not by the packager
interpreting content.

## Boundary strings

`PINNED_SOURCE.json` boundary is emitted verbatim from the consumer-pinned strings
(synthetic fixture vs real-shaped). Changing either string is a schema change on both sides
of the producer/consumer boundary.

## Residual trust assumptions

1. Packaging completeness is producer-declared: the packager can omit bytes. Omission of a
   referenced artifact is consumer-detectable (strict resolution fails); omission of
   unreferenced bytes is not.
2. The packager does not verify that executor outputs are genuine measurement products —
   it aggregates whatever bytes exist in the input directories.
3. LLM raw transcript content honesty is producer-declared; transcripts are included so their
   bytes are digest-pinned and inspectable, never because their content is verified.
4. `producer_reference.merge_commit` is a packaging-time declaration of provenance, not a
   machine-verified fact.
