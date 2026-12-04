# Baseline defect witness retention evaluator — design and evidence boundaries

Date: 2026-12-05. Lane: iteration-2 admission evidence preparation (task 37).
Status: evaluator implemented, **never applied to any real candidate cohort**.

## Purpose

The iteration-2 admission vocabulary `retained` / `excluded` / `unknown` is
pinned **baseline defect witness retention** only — a disjoint lane from the
direct requires-witness vacuity evaluator (`scripts/replay_requires_witness.py`,
whose `nonempty_witness_replayed` vocabulary must never appear here). This
evaluator answers one narrow question: is the digest-pinned baseline defect
witness input inside the candidate contract's admitted input region?

## Witness availability (confirmed in the feasibility investigation)

- The vendored replacement chain (`PINNED_SOURCE.json`,
  `measurement_rows_derived.json`, `llm_contract_benchmark.json`) contains **no**
  concrete defect witness inputs — verdicts and labels only.
- Specimen-level witnesses DO exist at
  `proofs/<lang>/<specimen>/<DEFECT>/replay.json` (71 files), each with a
  `counterexample` input object. All five iteration-1 false-acceptance defect
  ids (PY03-D05, PY04-D10, SOL03-D02, TS03-D05, TS03-D09) are covered.
- These witnesses were never digest-pinned into the replacement chain. This
  lane adds `proofs/replacement_recheck/baseline_defect_witnesses.json`
  pinning sha256 of each replay file. `PINNED_SOURCE.json` is unchanged.

## Design decisions

1. **Pin manifest separate from PINNED_SOURCE.** The manifest records defect
   id, specimen, replay path, sha256, byte count, and a provenance
   classification. It never re-vendors bytes — the evaluator reads the
   specimen file and verifies the digest fail-closed before use. Pin integrity
   is not truth of witness content.
2. **Exact-set param match.** Witness keys must exactly equal the candidate
   parameter set. TS03-D05 is the cautionary case: the benchmark case uses
   params `[n, i]` while the witness carries `[n, page, per_page]`. Any
   missing or extra key yields `unknown` — keys are never silently ignored
   or padded.
3. **Bounded fragment, mirroring #587's replay fragment**: integer/bool
   literals, identifiers, `&& || !`, comparisons, `+ - * / %`, parentheses.
   Division truncates toward zero; modulo takes the dividend's sign. Mixed
   bool/int equality is unsupported (Python conflates `True == 1`; mumei
   typing never does). Bool witnesses must be exactly `true`/`false`.
   Anything outside the fragment is `unknown`, fail closed.
4. **Integer ranges.** Witness values are checked against declared parameter
   types (i8..u64). SOL03-D02's `paid = 2000000000000000001` fits i64, so a
   correctly-typed candidate is not rejected for width — but a narrower type
   (e.g. u32) yields `unknown` rather than silent wrapping. Being inside i64
   is not evidence of anything beyond arithmetic evaluability.
5. **Provenance recorded, never promoted.** Two classes exist in the corpus:
   `mumei_counterexample_on_buggy` (44) and `hand_picked` (27). Both are
   caller-supplied fixture witnesses. Neither is stronger evidence than the
   other; the classification is recorded for audit transparency only.
6. **Type metadata is mandatory.** Every candidate parameter must carry a
   declared type of exactly `bool` or one of the integer types — evaluation
   without types never reaches a verdict. Malformed artifacts are fail-closed
   at two distinct boundaries: structurally invalid pin manifests (non-dict
   entries, missing required keys, duplicate defect ids) are `not_established`
   because no evaluation can happen; malformed pinned witness content (bad
   JSON, `inputs` not a list, `values` not an object) is `unknown` because the
   pin is valid but the witness is unusable. Exactly one input named
   `counterexample` is required — there is no first-input fallback — and
   `replay_path` must be a relative path inside `proofs/`; absolute paths and
   traversal are malformed evidence references even when digests match. The vendored producer chain
   (`measure_replacement_recheck.py`) exempts the manifest by exact name only —
   The manifest lives OUTSIDE `vendored/` (`proofs/replacement_recheck/`), so
   the measurement chain's fail-closed invariant — every file in `vendored/` is
   pinned in PINNED_SOURCE — is untouched; no exemption exists anywhere.
7. **Verdict vocabulary.** `retained` / `excluded` / `unknown` /
   `not_established`. `not_established` means the evaluation never happened —
   the pin manifest itself is unreadable or schema-invalid. An executed
   evaluation hitting a fail-closed boundary (param mismatch, fragment-outside
   syntax, digest tampering, missing witness bytes) is `unknown`; the two are
   never interchangeable.
   Nothing here is correctness, adequacy, separation, resolution, detection,
   or semantic-equivalence evidence.

## Not verified / open

- The evaluator has **not** been applied to any real candidate cohort — only
  synthetic requires expressions in tests. Iteration-2 admission use requires
  the frozen evaluation plan (separate lane).
- Witnesses whose values carry non-scalar types (arrays, records — e.g.
  GO01-D04's `parts` array) are `unknown` under the scalar fragment. Whether
  a bounded array fragment is ever warranted is undecided and out of scope.
- TS03-D05's param mismatch means its witness cannot currently be replayed
  against any candidate using the benchmark-case parameter names. This is a
  true negative the evaluator must preserve, not a defect to repair.
- Pin integrity guarantees only that bytes are unchanged since pinning —
  the specimen witnesses themselves remain fixture-declared evidence about
  the original buggy/fixed pair, never re-derived ground truth.
