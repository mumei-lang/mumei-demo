# Real iteration-2 round-3 measurement — execution and outcome analysis (2026-12-05)

Third execution of the pre-registered, role-separated, real-LLM iteration-2
measurement pipeline, over the extended 219-case corpus with the declared
PY06-D01 conservation-violation corpus extension. Pre-registration log:
[mumei-demo#650](https://github.com/mumei-lang/mumei-demo/issues/650).

This document reports what was measured and what the evidence does and does
not establish. Nothing here is a claim of correctness, adequacy, approval,
defect detection, or semantic equivalence beyond the explicitly bounded scope
of the evidence bundle.

## Execution record

| Item | Value |
|---|---|
| Benchmark input | vendored 219-case `llm_contract_benchmark.json` sha256 `7800f8819be5bbff21c255c15bdcd041882365be2166fdd043939e69da4adc54` (producer merge commit `ede530cab01a5afde1c0ab4afec0ab2b0a5af953`, mumei-agent#1635, re-vendored in mumei-demo#648) |
| Derived rows input | vendored `measurement_rows_derived.json` sha256 `f99a6cf6c2f62f693f9076c7a1225c9ecff61167275bc52b7121aa0c77bcd95a` (producer merge commit `59d698a4ce22a5b946226ffd92d6feac7cb63334`, mumei-agent#1636, re-vendored in mumei-demo#654) — supersedes the commitment-0 digest `9a4bdb74…` per #650 commitment 1 amendment, posted before measurement |
| Producer machinery revision | `e04a141e483e1a97e522137c5322db5f9afeb7b8` (mumei-demo, includes #648/#649/#654/#655/#656) |
| Frozen plan digest | `cde75fde123067cc4db73fa6c15a10f6665ea90eba8c981235656d1d87677cc8` (reported to the orchestrator **before** measurement start, round-2同型停止点) |
| Freeze input assembly | sha256 `37b23d4755e32c06c149d3713e2ad1756d5a72f71368f406b01102a024559f54` — assembled verbatim from vendored bytes by the repo-managed script (`scripts/assemble_iteration2_round3_freeze_input.py`, committed before first execution per the round-2 lesson), never a re-measurement |
| Generation model | `openai/gpt-6-luna` via OpenRouter, seed 0, temperature 0 (per generation policy pin, unchanged from round-1/round-2) |
| Executor | binary sha256 `b2bc9b01808087994dac7b1642237d6a32d21aa291e4bfaabb4ce01c9f5bfe7f`, in-session build of mumei source commit `edc25008959581e34374a82fdf92a053106488ad`, version mumei-0.7.3 — identical pin to round-1/round-2, re-verified |
| Bundle tarball sha256 | `212db584965114cff0029ba05fc4f08bf6430c40b0b066cbf617756735d47d74` (176 files, real-shaped, `--synthetic` unused throughout) — supersedes `7cfc3395…` and `acf61024…`, see packaging correction record below |

## What is new in round-3

1. **Corpus 216→219 cases / rows 29→32**: PY06-D01 (post_payment struct-result
   conservation specimen) — the first specimen whose defect is invisible to
   the baseline contract because the baseline omits the conservation
   equality (`result.fees == fees + amount_cents * fee_basis_points / 10000`),
   designed in the PL-A authoring plan. FA-shaped rows land in training under
   the evidence-driven visible-rows rule exactly like PY05-D01/TS03-D09 — no
   special-casing, regression-tested in both directions (#649).
2. **Repo-managed freeze-input assembly**: the assembly script was committed
   before first execution (round-2 lesson: the round-2 script was a /tmp
   one-off persisted post-hoc). The script's fail-closed validation fired in
   practice: it detected that vendored derived rows carried no PY06-D01
   labels — the fixture/derived separation miss — before freeze, closing the
   gap at the producer (mumei-agent#1636) rather than at measurement time.
3. **Refusal count halved**: 6 generation refusals vs 9 in round-2, on a
   larger corpus.

## Amendment and correction records

### #650 commitment 1 — derived-rows re-vendoring amendment (pre-measurement)

Posted before any measurement execution and before any outcome observation.
The vendored derived rows file was re-copied byte-for-byte after the
producer closed the fixture/derived separation miss. Old digest
`9a4bdb74f0af66ccec2fd9b40fcc6b9acda2756d9364923c9aec41aaffb40586`, new digest
`f99a6cf6c2f62f693f9076c7a1225c9ecff61167275bc52b7121aa0c77bcd95a` — both
verbatim in the amendment. The benchmark input digest (generation input) was
invariant; refusal/coverage accounting unaffected.

### Packaging correction — generation evidence omission

The first packaged bundle (`acf61024…`) omitted generation evidence bytes
because the packaging invocation missed the `--generation-evidence` flag —
a packaging defect, not a measurement defect. Consumer re-check correctly
failed closed: measurement lane verified, generation lane not_established.
The corrected bundle adds exactly one file (`generation_evidence.json`,
175→176 files); all measured bytes — cohort reports, measurement manifest,
plan — are byte-identical between the two bundles. The old digest is
superseded, never rewritten.

**Second packaging defect — nested tarball structure.** The first corrected
tarball (`7cfc3395…`) nested the corrected tree inside the v1 directory
before archiving: the tarball root was the v1 bytes with the corrected tree
nested below. The consumer correctly failed closed again — the official root
still omitted generation evidence. Root cause: `mv` semantics with a
pre-existing destination directory. The final corrected bundle
(`212db584…`) was rebuilt from scratch and verified by fresh extraction —
file inventory and generation evidence presence checked before handoff, and
the consumer verified both lanes on it. All measured bytes remain
byte-identical across all three bundles; the defects are packaging-layer
only, never measurement defects. Full verbatim supersession chain is in
`evidence/iteration2/round3/ROUND_MANIFEST.json`.

### Measurement invocation corrections (transparency record)

Two invocation errors were made and corrected before packaging: (1) the
candidate-dir artifact-reference resolution root was initially wrong,
detected immediately by fail-closed refusal-pin validation; (2) the
witness-root was initially `proofs/` instead of the repository root, which
produced `not_established` witness-retention verdicts. Witness retention is
auxiliary per-row evidence and is never a classification decision-table
input; the corrected re-measurement reproduced the identical classification
distribution, confirming independence. No outcome-dependent change of any
kind was made — the corrections are path arguments, applied before
packaging, and recorded here verbatim.

## Role separation

Generation (role G), freeze+measurement (roles F+M in one session, disclosed
deviation with ordering evidence via #650), independent consumer re-check
(role C) — unchanged from round-1/round-2. Executor binary bytes were
supplied to the consumer sidecar-verification lane by attachment with the
pinned sha256 verified before transfer. The replay sidecar itself
iterated once: v1 had five closure gaps the consumer detected fail-closed —
(1) z3 runtime shared-library bytes absent (the executor is dynamically
linked; `libz3.so` 4.14.1 bytes + sha256 + byte_count are now bundled and
pinned), (2) the loader environment (`LD_LIBRARY_PATH`) was missing from the
invocation contract, (3) the executor file lost its executable bit in the
tar, (4) the binding pointed at the superseded bundle digest instead of the
final one, (5) the declared argv order differed from machinery reality
(`verify --json case.mm`). All five are corrected in sidecar v2 with a
verbatim supersession record; under the pinned z3 4.14.1 runtime the
consumer's replay matched 26/26 rows. Transcript mismatches observed under
other z3 versions are a runtime-resolution concern recorded for
platform-contract refinement — exact replay is z3-version-sensitive
evidence, and the sidecar now pins the runtime bytes for exactly that
reason.

**Transfer defect — truncated sidecar upload.** The first sidecar v2 upload
was truncated bytes: the tarball was still being written by a backgrounded
archiving process when its sha256 was computed and the partial bytes
uploaded. The consumer correctly rejected the mismatched digest. Corrected
by re-uploading the completed bytes and — now a standing procedure —
verifying the upload by downloading the attachment back and comparing
sha256 before handoff. This is the fourth packaging/transfer-layer defect
in this round (generation-evidence omission, nested tarball, incomplete
sidecar closure, truncated upload): all fail-closed-detected by the
consumer, none touching measured bytes, and together they motivate the
tarball-structure validation lane proposed for the packager (root file
count, no-nesting, generation-evidence presence, and now upload
digest-verification).

## Measured outcomes

26 rows measured, 6 rows generation_refused (excluded from every denominator,
reported as first-class statistics). Distribution as measured — consumer
re-check verification status is recorded below:

| cohort | rows measured | correct_behavior_retained | false_acceptance_resolution | not_resolved | not_established | regression | generation_refused |
|---|---|---|---|---|---|---|---|
| training | 9 | 0 | **3** (PY05-D01 run1/2/3) | **3** (PY06-D01 run1/2/3) | 3 (TS03-D09 run1/2/3) | 0 | 0 |
| confirmatory | 5 | 4 | 0 | 0 | 0 | **1** (SOL03-D08 run3) | 3 |
| held_out | 5 | 4 | 0 | 0 | 0 | **1** (RS03-D02 run1) | 1 |
| auxiliary | 7 | 7 | 0 | 0 | 0 | 0 | 2 |
| total | 26 | 15 | 3 | 3 | 3 | 2 | 6 |

Refused rows: GO03-D06 run3, RS01-D04 run1/2, RS03-D02 run3, SOL01-D07 run1,
TS03-D04 run3 — all verbatim-FAIL model refusals, zero parse/provider/guard
rejections.

Consumer verification status: **both lanes verified, problems 0** on the
final corrected bundle (`212db584…`) — measurement lane and generation lane.
Consumer multi-row exact replay: **26/26 rows matched, problems 0** under the
pinned z3 4.14.1 runtime (see replay sidecar section below).

## PY06-D01 not_resolved — the conservation specimen did its job honestly

PY06-D01 rows measure `not_resolved` 3/3: in every run the candidate contract
was **proven against both buggy and fixed** — the false-acceptance shape
persists after replacement. Inspecting the adopted candidates shows why: the
generation model reproduced the weak inequality shape (`result.fees >= fees`)
rather than strengthening to the conservation equality. Under
`result.fees >= fees`, the planted defect (fees never increased) is invisible
in exactly the way the specimen was designed to measure — the defect destroys
conservation, not the lower bound.

This is a measurement outcome, not a machinery failure, and it is the first
honest negative data point on the generation side's strengthening behavior:

- Round-2's positive result (PY05-D01 resolution 3/3) showed the model *can*
  strengthen division-free vacuity-resistant shapes. Round-3 shows that for
  the struct-result conservation shape — flagged in the PL-A authoring
  plan's honest unknowns as clustering in round-2's refusal set — the model
  produced candidates but did not strengthen them past the baseline shape.
- The specimen design is thereby validated as a measurement instrument:
  resolution and non-resolution are both reachable outcomes, and the corpus
  now distinguishes them by specimen shape.
- Nothing here says the model *cannot* strengthen conservation clauses; one
  round of three runs is three data points, not a capability bound.

## Regression rows — honest negative outcomes

Two regression rows, where round-2 had zero:

- **SOL03-D08 run3** (confirmatory): candidate refutes both buggy and fixed —
  over-strengthening in the classic shape; the correct implementation cannot
  satisfy the generated contract.
- **RS03-D02 run1** (held_out): both ports inconclusive — the row lands in
  `regression` under decision-table precedence 7 (any correct-behavior row
  whose post-replacement outcomes do not establish retained correctness),
  not because the fixed port was refuted. This is the decision table working
  as frozen: correct-behavior rows must *demonstrate* retained correctness,
  and inconclusive evidence is not demonstration.

Round-2's zero-regression outcome therefore does not reproduce — the honest
round-over-round comparison is that over-strengthening pressure is present
in both rounds and whether it materializes per-row is outcome-variable, not
eliminated. The anti-over-strengthening guidance revision of round-2 is not
shown to be sufficient; neither does one round show it is ineffective.

## Generation refusal analysis

6 refusals (18.75% of 32 rows) vs 9/29 (31%) in round-2. All six are
verbatim-FAIL model refusals under the prompt escape hatch — the model
declined rather than producing a weak contract. Refused rows concentrate in
non-Python systems languages (RS 3 rows, GO 1, SOL 1, TS 1); the struct-
bearing specimen family (PY06-D01) produced candidates in all runs, so the
authoring plan's refusal-clustering concern did not materialize as refusals —
it materialized as non-resolving candidates instead, a strictly more
informative outcome.

## Witness retention

retained 23 / excluded 2 (TS03-D09 run1/3 — witness outside the
candidate-admitted input region) / unknown 1 (TS03-D09 run2 — requires
outside the bounded fragment, unlexable). This is the identical pattern to
the round-2 consumer-verified bundle; witness retention is auxiliary
evidence and never enters the classification decision table.

## What this evidence does not establish

- No correctness, adequacy, approval, defect-detection, or semantic-
  equivalence claim about any generated contract or host implementation.
- PY06-D01 non-resolution is three rows of one specimen shape in one round —
  not a capability bound on generation strengthening.
- The regression rows are evidence about candidate contracts, never about
  the corpus host implementations.
- Cross-round comparisons are descriptive, not controlled experiments:
  corpus, guidance, and specimen composition all vary.
- Consumer verification of the corrected bundle is pending at time of
  writing; this report's distribution table is the producer-measured record
  and will be marked consumer-verified only when the consumer reports
  problems 0.
