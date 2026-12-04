# Iteration-2 measurement executor — design, boundaries, residual trust assumptions

Date: 2026-12-05. Implementation: `scripts/measure_iteration2.py` (producer-side machinery).
Everything in this document is machinery description — no real measurement has been executed,
no real cohort outcome exists, and nothing here is evidence of any correctness property.

## What the executor does

The executor runs a frozen v2 evaluation plan against pinned candidate artifacts:

1. **Session start is the executor's first action.** Nothing is read before it. Every input
   read — plan, candidate manifest, iteration-1 artifact, candidate bytes, policy document —
   is measurement-phase. Executor-produced access logs never legitimately contain
   `pre_measurement` entries; any such entry is external contamination or an instrumentation
   error and consumers fail closed on it (enforced by the measurement-manifest validator).
2. **Binary digest verification precedes any binary execution.** Input artifacts (plan,
   manifest, iteration-1) are read first — they are measurement-phase reads like everything
   else — but no binary invocation happens before the pinned mumei binary's raw bytes are
   measured and compared against `measurement_executor.binary_sha256` in the frozen plan.
   Mismatch → measurement incomplete: the binary never executes, no outcomes exist, no
   invalidation record is issued (invalidation records exist only for measurements that were
   contaminated *after* starting).
3. **Pre-outcome input validation is fail-closed.** Plan schema validity (`validate_plan_v2`),
   embedded plan digest self-consistency, candidate manifest schema coverage
   (`validate_candidate_manifest` — exact keys, no duplicates/missing/extra), manifest
   digest/byte-count against the frozen pin, per-entry byte_count agreement with artifact
   bytes, candidate artifact structural validity against the iteration2-candidate/v1 shape,
   iteration-1 artifact digest against the baseline-labels binding, reference port bytes
   cross-checked against the iteration-1 port pins (`pins.ports.{id}/run{N}`), atom/params/
   struct compatibility between candidate and port (`check_compatibility`), and policy
   document existence + digest against the frozen pin. Any failure → measurement incomplete,
   no record, no manifest, no evidence.
4. **Row execution is mechanical.** Per row: contract substitution (pinned port headers,
   byte-preservation enforced by construction), buggy/fixed verifies, direct requires-witness
   vacuity evaluation (with the plan digest mandatory), baseline witness retention evaluation.
   Evaluator artifact bytes are written to the output directory; their digests are
   machine-transcribed into report rows. Classifications are the frozen decision table applied
   by `validate_iteration2_v2_schemas.reapply_classification` — the same code consumers use,
   so consumer re-application is exact rather than approximate.
5. **Abort semantics.** A pinned-artifact digest mismatch detected mid-measurement is an
   invalidation trigger: measurement aborts, an invalidation record (v0) is issued with
   `invalidation_effect: entire_measurement` and `salvage_performed: false`, earlier cohort
   report bytes are preserved as evidence but never become verified, and **no completion
   manifest is issued**. Aborted cohorts never produce partial reports.
6. **Completion.** When all four cohorts complete, a measurement manifest (v0) is issued with
   all-measurement-phase access entries, executor identity transcribed exactly from the plan
   pin, and an explicit `invalidation_occurred: false` declaration.

## Artifact reference scheme (deterministic, pinned)

Reference namespaces are disjoint by scheme: **input artifact references**
(`artifact://candidates/...`, `artifact://policy-document`, `artifact://candidate-manifest`)
are location-addressed — `artifact://<relative-path>` resolves to `<candidate-dir>/<relative-path>`
and bytes are digest-verified at measurement time. **Generated artifact references**
(`artifact://iteration2/...`) are executor outputs resolved by the bundle packager, never
re-read as inputs. The plan itself is excluded from the access log because plan integrity is
verified through the bundle role digest chain (the manifest binds to the plan by
`evaluation_plan_digest`), not through access logging.

Generated artifacts use references that must match bundle packaging:

- `artifact://iteration2/vacuity/{id}/run{run}` — vacuity evaluator artifact
- `artifact://iteration2/retention/{id}/run{run}` — retention evaluator artifact
- `artifact://iteration2/row-evidence/{id}/run{run}` — raw verifier output, substitution digests, and source port digests (`source_buggy_mm_sha256`/`source_fixed_mm_sha256`) so consumers can re-inspect substitution evidence

Candidate artifacts are referenced verbatim from the candidate manifest entries.
Input artifact files are **location-addressed**: `artifact://<relative-path>` resolves to
`<candidate-dir>/<relative-path>`, and bytes are digest-verified against the pin at measurement
time. Location-addressed resolution is what makes mid-measurement digest mismatch detection
meaningful: the pinned bytes either match at the pinned location (measure) or they don't
(trigger). Content-addressed lookup would silently relocate tampered content and make the
trigger unreachable, so it is deliberately not used.

## Access log semantics

Entries record evidence-bearing artifact access; reads and writes are not distinguished.
The primary coverage evidence is the measurement-phase **read of each cohort's candidate
artifacts** (one entry per row, scope = the cohort). Generated vacuity/retention/row-evidence
writes are logged with scope `all` in reference-resolvable form. Plan, report, binary, and
scratch files are out of scope: plan/report integrity is verified through bundle roles and
digest chains, not access logging; the binary never enters the log because its digest pin is
byte identity only.

## What the executor never does

- Never computes verdicts semantically — classifications are table applications with their
  inputs preserved in the row for consumer re-application.
- Never re-derives frozen booleans — `is_false_acceptance`/`is_correct_behavior` are
  transcribed from frozen baseline labels.
- Never issues partial reports for aborted cohorts.
- Never issues an invalidation record for pre-outcome validation failures (incomplete
  measurement is absence of evidence, not invalidation).
- Never claims the binary bytes that were measured are the bytes that executed — the digest
  pin is byte identity at measurement time, nothing more.

## Residual trust assumptions (producer-declared, not machine-verifiable)

1. **Actor identity and timestamps are declared.** The executor states who ran the measurement
   and when; nothing in the machinery can prove either.
2. **Access-log completeness is producer-declared.** A dishonest executor can omit accesses or
   fabricate entries. The log is evidence of what the producer claims happened, nothing more.
3. **Trigger non-firing is not detectable.** If a digest mismatch occurred and the executor
   concealed it, no machinery in this repository can detect the concealment. The invalidation
   record mechanism binds *honest* executors; it does not compel honesty.
4. **Verifier operational behavior is input, not verdict.** `proven`/`refuted` outcomes are
   transcribed from verifier output. The verifier's own correctness is out of scope.
5. **Binary execution identity.** The digest pin proves which bytes were measured before
   execution; it does not prove those bytes were the ones the OS actually ran (path swapping,
   LD_PRELOAD-style interference are outside the trust model).

## Synthetic rehearsal status

All tests use a mock verifier binary and synthetic candidates. Reports produced in rehearsal
are marked `"synthetic": true`. No real candidates exist, no real measurement has run, and no
real freeze has been executed. The machinery's own validation (schema validation of produced
reports and manifests against the v2/v0 validators) is tested as part of the suite.


## All-cohort baseline binding preflight (integration-audit amendment)

The executor validates `baseline_labels_binding` for **every** cohort, not only
training: artifact_schema exact (`mumei-demo.replacement-implementation-recheck/v0`),
sha256 matching the actual input artifact bytes, row_mapping covering exactly
the cohort keys with canonical `rows[id=X,run=Y]` references. Divergent
references across cohorts are never reconciled — a plan whose cohorts bind to
different references is incomplete fail-closed, as is any stale digest in
confirmatory/held_out/auxiliary.

Reference schemes are location addressing only, never evidence class: both
real measurement and synthetic rehearsal use `artifact://` for producer
filesystem artifacts. Evidence class is machine-enforced through the bundle
synthetic_fixture/boundary, the report synthetic boolean, and plan
provenance/executor mode — never through URI prefixes.
