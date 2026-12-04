# Replacement implementation re-checking: measurement results

Date: 2026-12-04. Measurement lane for mumei-demo#541 implementing the accepted design of mumei-agent `docs/analysis/2026-12-04-implementation-rechecking-feasibility.md` (#1567). Deterministic, offline, no LLM or network use. Raw evidence: `proofs/replacement_recheck/measurement_report.json` (digest-bound; every consumed artifact pinned before outcomes were observed).

## Disclosure, verbatim and binding

The reference ports were hand-written with knowledge of the defects. These results measure **contract separation power on reference implementations only** — never live defect detection, never original-language implementation correctness, never specification adequacy, never approval, never semantic equivalence. There is no acceptance-rate target and nothing was tuned against known false acceptances.

## Inputs and pins

- replacement fixture, derived measurement rows, and the LLM-contract benchmark fixture, vendored byte-for-byte from `mumei-lang/mumei-agent` commit `2fa67dafd103b3b473682a30b0d8f8ae2b6aa3c1` (`proofs/replacement_recheck/vendored/PINNED_SOURCE.json`, fail-closed validation)
- both reference port files per case pinned by sha256 before any solver run; fixed-side pins cross-checked against the benchmark fixture's `reference_fixed_mm_sha256` (26/26 match); buggy-side pins are explicitly consumption-time pins and are not represented as pre-registered upstream evidence
- vendored replacement fixture, derived measurement rows, benchmark fixture, mumei binary, and the consuming mumei-demo commit are recorded in the execution manifest before any outcome is observed
- mumei binary pinned: sha256+version `mumei 0.7.3`, source commit `addc323d7ab5f6eecbd1754588945db96d2240c2` — the binary was rebuilt from this exact pinned commit for the measurement (operator-declared build-time input, never post-hoc inferred), matching the source commit of the producer validation evidence
- primary cohort exactly as pre-registered and mechanically frozen in the runner/report: 26 iteration-justified rows = 3 baseline false-acceptance + 23 baseline correct; the 4 unused fixture entries form a fully separated auxiliary cohort and never enter these denominators
- all 71 reference port pairs are re-checked at execution time: everything before `body:` (prelude, structs, signature and contract header) must be byte-identical across each buggy/fixed pair, otherwise the measurement fails closed

## Results (primary cohort, 26 rows)

| classification | count | reading |
|---|---|---|
| false-acceptance resolution | 0/3 | no strengthened replacement contract resolved a benchmark false acceptance |
| regression | 3/23 | `GO03-D06` runs 1–3: post-replacement `refuted`/`refuted` — the replacement contract refutes *both* implementations, i.e. it is too strong: even the correct implementation cannot satisfy it |
| correct-behavior retained | 20/23 | separation power preserved on correct baseline rows |
| not established (vacuity) | 3 | `TS03-D09` runs 1–3 (all three baseline-FA rows): post-replacement `proven`/`proven` — the contract does not separate at all, and because the buggy port is *proven* there is no satisfiability witness, so the vacuity control cannot discharge: honestly `not_established` rather than any resolution claim |

Negative results are the headline: **internal validation clean was indeed not bug detection.** The three false-acceptance rows that carried admitted replacements are entirely unresolved — the replacement contracts either fail to separate the implementations (TS03-D09) or, in the correct cohort, over-strengthen into rejecting the correct implementation (GO03-D06). No replacement contract demonstrated the strict separation shape (buggy refuted, fixed proven, vacuity witnessed) anywhere in the cohort.

## Methodological notes

- vacuity control semantics replicate `run_contract_bench.vacuity_result` verbatim: a spec-contradiction rejection of the `ensures: false` control counts only when the buggy port is refuted, because a buggy refutation witnesses that some input satisfies the requires clause. Without that witness no outcome claim is made.
- contract substitution touches only the `requires`/`ensures` clause lines; prelude, struct definitions, signature and bodies remain byte-identical (structurally enforced, negative-tested).
- baseline outcome labels are preserved verbatim from the benchmark fixture; post-replacement outcomes live in separate namespaced fields.
- solver-version note: an initial run used a `0.7.2` binary whose source commit could not be honestly established; the binary was rebuilt from the pinned commit (`0.7.3`) and the measurement re-executed — classification outcomes were identical across both runs, and only the commit-pinned run is evidence. `measurement_integrity` in the report is pipeline integrity only, never a semantic outcome claim.

## Negative controls

`tests/test_replacement_recheck.py` (36 tests): digest mismatch, unpinned extra file, missing required pin entry, path traversal in pins, cohort mixing (flipped iteration-justified violates the frozen denominator), malformed fixture keys, vacuity-control failure modes (control proven, contradiction without buggy witness), substitution byte-identity plus explicit body/prelude tamper rejection, execution-time port-pair header mismatch, exact struct-definition mismatch, compatibility fail-closed, baseline-label non-overwrite, auxiliary cohort separation, missing replacement and fixed-port digest mismatch as denominator-visible `not_established` rows, solver operational failure as `not_established`, deterministic manifest/report generation, and committed-report denominator and pin well-formedness. `proofs/replacement_recheck/measurement_report.schema.json` freezes the report surface, including the prohibition on merged baseline outcome fields.
