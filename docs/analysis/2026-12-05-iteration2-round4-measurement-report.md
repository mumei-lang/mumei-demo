# Real iteration-2 round-4 measurement — execution and outcome analysis (2026-12-05)

Fourth execution of the pre-registered, role-separated, real-LLM iteration-2
measurement pipeline, over the extended 228-case corpus with the declared
PY07-D01/PY08-D01/TS04-D01 corpus extensions and the R1 guidance revision
(exactness-completion permission) live in generation. Pre-registration log:
[mumei-demo#671](https://github.com/mumei-lang/mumei-demo/issues/671).

This document reports what was measured and what the evidence does and does
not establish. Nothing here is a claim of correctness, adequacy, approval,
defect detection, or semantic equivalence beyond the explicitly bounded scope
of the evidence bundle.

## Execution record

| Item | Value |
|---|---|
| Benchmark input | vendored 228-case `llm_contract_benchmark.json` sha256 `de4d19297a0a6dc9f622aee74b7fb0c7c65af1fd2f71cd317bef163fca14c2b3` (producer merge commit `a9fc266d47bdf79bd914a637eca0dce6a8c0c6dd`, mumei-agent#1637/#1639, re-vendored in mumei-demo#669) |
| Derived rows input | vendored `measurement_rows_derived.json` sha256 `f1cf7d50cbf06f9c78c779a667174cc94d610e1449b1aee93fb64019c2d597ec` — same producer chain |
| Producer machinery revision | `ead82d628f34bd5bc9b08d4d4abf56adcedaf046` (bundle packaging) / `e8f8f39b94337bd61c243a65f25d84fd29659cfe` (final sidecar, post-#680) |
| Frozen plan digest | `59b39d3ccf9137d47cb850fdf704e5063fabb097afb64dc158b0677ea2f694ef` (reported to the orchestrator **before** measurement start, round-2/3同型停止点 — acknowledged) |
| Freeze input assembly | sha256 `823c58bc85ce0992b2e2607fea388209bfd309eeacc52840f09022e41597a107` — assembled verbatim from vendored bytes by the repo-managed script `scripts/assemble_iteration2_round4_freeze_input.py` (committed in #681 after execution; executed-bytes verification: re-execution of the committed bytes reproduces rows/ports/vendored-input pins byte-identical, the only divergence being the `mumei_demo_commit` provenance pin, which records the assembly-time commit by design) |
| Generation model | `openai/gpt-6-luna` via OpenRouter, seed 0, temperature 0 — policy.json sha256 `56174328fde378a0d475eaf234435c03f5672a92d60a15a9264275f1631abc9d` (identical pin to round-1/2/3) |
| Executor | binary sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`, mumei source commit `edc25008959581e34374a82fdf92a053106488ad`, version mumei-0.7.3 — identical pin to round-1/2/3, re-verified; z3 runtime 4.14.1.0 closure confirmed post-invocation (`LD_LIBRARY_PATH=/opt/z3-4.14.1/lib`, soname resolution verified) |
| Bundle tarball sha256 | `5b7c5ab02c923e5212c4a77ca81f92f04562568982e46d1055bd9b3d4ac7163d` (225 files — flat root, no nesting, validator pass; `--synthetic` unused throughout) |
| Replay sidecar sha256 | `d52b6d7a71d0a39ae741b691c26aa8e015312065b32704b1b17e90d2035b1552` (104075145 bytes, 199 inventory files, schema `mumei-demo.iteration2-replay-sidecar/v1`) — supersedes `58e1db97487109a96373b074c5983376284a9d7dc326dab253e09f043c25bd55`, see packaging correction record below |

## What is new in round-4

1. **Corpus 219→228 cases / rows 32→41**: PY07-D01/PY08-D01/TS04-D01 declared
   corpus extensions (9 rows). FA-shaped rows landed in training under the
   evidence-driven visible-rows rule exactly like PY05-D01/PY06-D01 — all 18
   FA-shaped rows (6 defects × 3 runs) in training, never hardcoded.
2. **R1 guidance revision live**: the exactness-completion permission
   (STRENGTHENING_PRINCIPLES digest pre-change `719866f5…` → post-change
   `93834a10…`) was merged in #666 *after* the pre-registration commitment
   posted — the commitment-first ordering verified by fail-closed digest
   comparison at generation freeze.
3. **Vacuity control witness closure**: witness raw values included in both
   the measurement artifacts (schema v1) and the replay sidecar — closing
   the round-3 missing_evidence design gap.
4. **First full-workflow validation**: the integration.yml conflict-debris
   repair (#678) plus test maintenance (#679) made the evidence-contract
   lane fully green for the first time since the corpus extension chain.

## Amendment and correction records

### Packaging corrections — sidecar iteration (verbatim)

1. **Machinery gap — generation-refused rows**: the #672 sidecar packager
   required vacuity artifacts for every plan cohort row, but
   generation-refused rows carry no measurement. Packaging fail-closed
   stopped on exactly the 7 refused rows. Fixed in #677: rows declared in
   the generation refusals artifact are annotated with an explicit
   `vacuity_witness_absent_reason` — never silently skipped.
2. **Coverage regression (consumer finding 1)**: the first sidecar
   (`58e1db97…`) omitted baseline witness replay inputs — consumer stage-2
   baseline witness retention recomputation went missing_evidence on every
   row, a regression against round-3 closure. Fixed in #680: the pin
   manifest plus every pinned replay input file is now embedded,
   digest-validated fail-closed. Final sidecar `d52b6d7a…` supersedes
   `58e1db97…`; measured bytes untouched.
3. **Schema version reuse (consumer finding 2)**: the round-3 ad-hoc v2
   sidecar and the round-4 one-shot sidecar shared the schema string
   `mumei-demo.iteration2-replay-sidecar/v0` with incompatible layouts — a
   semantic-versioning defect. Bumped to `/v1` in #680.

### Canonicalization spec ambiguity (verbatim consumer query)

`witness_sha256` pins are computed as `sha256(json.dumps(witness_raw_values,
sort_keys=True))` with **Python default separators** — implementation-dependent,
contract-undocumented canonicalization. Not a pin defect: the pin correctly
targets the witness values object (verified: default-separator serialization
reproduces the pin byte-for-byte; compact-canonical does not). Recorded as a
design gap candidate for portable-canonicalization migration.

### Generation integrity notes (verbatim from the generation role)

1. The first generation attempt stopped fail-closed on an HTTP 401 infra
   failure (model never invoked); after credential-binding correction it was
   re-run once — ruled not a measurement retry.
2. The generation role was executed by session 54 (originally the consumer
   role) due to org quota constraints — a role-mixing integrity limitation,
   recorded honestly. The blind boundary was maintained (outcome artifacts
   unread by the generation role).

### Workflow integrity — main branch breakage discovered during round-4

Merge-conflict debris (`||||||| parent of ba115b9f/d0ac703f` markers and
triplicated pytest lists) shipped to main in integration.yml via the #674
merge chain, failing every push-event workflow at startup. The debris was
repaired in #678 (union superset resolution); the union list then exposed
three latent test-maintenance failures (tests lagging intentional machinery
evolution — the frozen round-3 assembly script correctly failing closed on
the 41-row corpus, the pre-vendoring staging assertion invalidated by the
completed re-vendoring, and the v0-only schema validator lagging the #672
v1 artifact schema), fixed in #679. Neither the debris nor the latent
failures ever touched measured bytes.

## Role separation

Generation (role G — session 54 substitution, disclosed above), freeze +
measurement (roles F+M in one session, disclosed deviation with ordering
evidence — the frozen plan digest was reported to the orchestrator before
measurement start and the start acknowledged), independent consumer
re-check (role C). Bundle and sidecar bytes were transferred by attachment
with sha256 verified by re-download before every handoff (standing
procedure since the round-3 truncated-upload defect).

## Measured outcomes

34 rows measured, 7 rows generation_refused (PY03-D03/run3, RS01-D04/run3,
RS03-D02/run1, RS03-D02/run2, SOL01-D07/run1, SOL03-D08/run2, SOL03-D08/run3
— verbatim from the generation refusals artifact; excluded from every
denominator, reported as first-class statistics). 0 operational failures.

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
|---|---|---|---|---|---|---|---|
| training | 18 | 0 | **9** | 6 | 3 | 0 | 0 |
| confirmatory | 5 | 4 | 0 | 0 | 0 | **1** (RS01-D04/run2) | 3 |
| held_out | 4 | 4 | 0 | 0 | 0 | 0 | 1 |
| auxiliary | 7 | 7 | 0 | 0 | 0 | 0 | 3 |

Per-defect training detail: PY05-D01 resolution 3/3 (round-3 reproduction),
**PY06-D01 resolution 2/3** (round-3 was 0/3), PY07-D01 resolution 3/3,
PY08-D01 resolution 1/3, TS04-D01 not_resolved 3/3, TS03-D09 not_established
3/3 (unchanged from round-3 — the multi-line requires specimen remains
outside candidate capability).

## Consumer re-check verification record (verbatim from the consumer role)

- measurement lane verified / generation lane verified (both problems 0)
- stage0 verified problems 0 (sidecar v1 byte closure included)
- stage1 verified — decision-table re-application 34/34 rows identical
- stage2 verified problems 0 — all 4 components verified: baseline witness
  retention recomputation / row-field transcription / substitution +
  rendered digest / **vacuity control witness replay** (the round-3
  missing_evidence design gap fully closed — the consumer independently
  recomputed from the control witness raw values)
- stage3 verified problems 0 — deterministic artifact recomputation, 34 rows
- exact executor replay 34/34 rows: pinned executor + z3 4.14.1.0 runtime
  closure, diagnostics/status byte-identical. 32/34 rows also outcome-
  classification identical; 2 rows (PY08-D01/run2, RS01-D04/run2) have
  executor-output-identical but consumer-harness inconclusive/unsupported
  classification-mapping differences — no actual divergence, documented.

Consumer evidence persisted in consumer-pilot#172
(`evidence/iteration2-real-bundles/round4/`).

## What the evidence does and does not establish

Within the bounded scope of the pipeline vocabulary:

1. **The R1 guidance revision coincides with a measurable change on
   PY06-D01** (0/3 → 2/3 resolution). This is a single-defect,
   single-round observation over 3 generation runs — it is consistent with
   the exactness-completion permission working as designed, and it is not
   evidence of adequacy, generality, or correctness of the guidance. M4
   copy-shape baseline (42.3% byte-identical-copy-shaped candidates in
   round-3) contextualizes: resolution-through-copying is a measured
   failure mode of the metric itself, and the M-metrics of the
   pre-registration remain the analysis frame.
2. **TS04-D01 not_resolved 3/3** is an honest negative data point for the
   newest measurement-only specimen (structural vacancy strengthening —
   candidates did not strengthen).
3. **Regression RS01-D04/run2** (inconclusive/inconclusive post-replacement)
   is recorded verbatim — the second regression observed across rounds
   (round-3 had two). Nothing here establishes whether these regressions
   are guidance-induced.
4. The vacuity-control closure and exact-replay verification are
   measurement-integrity evidence only — never defect-detection or
   correctness evidence.

## Incidents recorded for the dot知見/report trail

1. **llm-misfire incident (pre-round, recorded verbatim)**: during specimen
   authoring, an audit invocation entered the LLM path because an API key
   was merely present in the environment — `llm_usage: null` confirmed no
   actual model call, all outputs discarded, and the machinery was fixed
   fail-closed in #667 (`--with-llm` explicit opt-in; env presence never
   enters the LLM path). The chain effect (a defect added to an audited
   specimen — unprecedented) motivated the TS04 measurement-only specimen
   separation principle: audit-scoreboard specimens and measurement-corpus
   specimens never mix.
2. **z3 runtime trap (verbatim)**: z3 shared-library resolution silently
   falls back to system z3 4.8.12 when `LD_LIBRARY_PATH` points at the bin
   dir instead of the lib dir — producing wrong-but-plausible outcomes.
   Correct path `/opt/z3-4.14.1/lib`; `z3_version` in JSON output must be
   verified post-invocation. The sidecar now pins the runtime bytes for
   exactly this reason.
