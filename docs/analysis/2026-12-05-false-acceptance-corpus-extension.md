# False-acceptance corpus extension — defect style analysis and PY05-D01

Date: 2026-12-05. Scope: corpus design only — no real LLM execution, no real
candidates, no freeze, no iteration-2 measurement. Consumer-pilot untouched.

## Why this lane exists

The iteration-2 corpus (26 rows, 10 defects) has exactly one false-acceptance
defect, TS03-D09. In the real iteration-2 measurement (2026-12-05) all three
TS03-D09 rows became vacuity-guarded `not_established` — the
`false_acceptance_resolution` decision path is structurally unmeasured.
This lane adds a vacuity-resistant false-acceptance specimen so a future
pre-registered measurement round can exercise that path.

## Defect style analysis

Findings from the existing corpus (`llm_contract_benchmark.json`, 213 cases):

1. **Every false-acceptance case in the corpus is vacuity-inconclusive.**
   All 13 `proven/proven` rows (TS03-D09, PY03-D05, PY04-D10, SOL03-D02,
   TS03-D05) carry `vacuity_flag=inconclusive`. Weak contracts that pass buggy
   code correlate structurally with vacuity-control failure.
2. **The real measurement failure mode was witness-replay arithmetic, not
   empty requires regions.** TS03-D09's vacuity record shows
   `division by zero in replay` — replaying the pinned witness through the
   strengthened candidate's requires hit a division-by-zero. Requires regions
   with trivially available integer witnesses still fail when the contract
   arithmetic can divide by a zero-valued witness variable.
3. **Vacuity resistance is therefore a structural property of the specimen:**
   - division-free (or denominator-guarded) contract arithmetic
   - requires region with simple small-integer witnesses
   - bounds tight enough that the solver raises complete witnesses

## Vacuity-resistant design criteria applied

PY05-D01 (`clamp_int` in new specimen `py-05-intutils`):

- **Defect**: off-by-one upper-bound leak — buggy returns `hi + 1` for `x > hi`
  where `hi` is required (CWE-193).
- **False-acceptance baseline**: the weak baseline contract
  `result >= lo && ((x >= lo && x <= hi) => result == x)` omits the upper-bound
  clause, so BOTH buggy and fixed verify — measured with the pinned binary
  (source commit edc25008, in-session build): buggy all clauses proved
  (exit 0), fixed all clauses proved (exit 0). Truthful `proven/proven`.
- **Separability**: the strengthened clause `(x > hi) => result == hi` verifies
  on fixed (proved) and fails on buggy (`fails_on_some_inputs`) — measured.
  The specimen can support a `false_acceptance_resolution` classification.
- **Vacuity resistance**: no division or modulo anywhere in the contract or
  the implementation. Requires region
  `lo >= 0 && hi >= lo && hi <= 1000 && x >= 0 && x <= 2000` — the pinned
  binary raises a complete witness `{x: 0, lo: 0, hi: 0}` with
  `provenance.complete = true` on the ensures_unsat control harness — measured.

## Corpus addition — established-rule compliance correction

Initial staging appended rows directly to the vendored benchmark. That violates
the established vendoring rule: `llm_contract_benchmark.json` is digest-pinned
immutable producer bytes (PINNED_SOURCE.json binds producer repo/commit/per-file
sha256 fail-closed). Corrected design:

- vendored benchmark bytes are UNTOUCHED (integrity guard test added)
- the 3 run rows are staged in `proofs/iteration2-corpus-extension/PY05-D01.rows.json`
  (schema `mumei-demo.iteration2-corpus-extension-staging/v0`) with explicit
  `staged_design_only` status
- integration path (established rule): the mumei-agent producer pipeline emits
  updated benchmark bytes, then re-vendoring updates PINNED_SOURCE — both are
  pre-registered future work, outside this corpus-design lane
- `EXPECTED_PORT_PAIRS` anti-tamper pin bumped 71→72 with a documenting comment:
  it is an execution-time integrity check over the living port tree, not outcome
  evidence — corpus extension legitimately extends the tree

## Original corpus addition notes

Three run rows (run1/2/3) added to `llm_contract_benchmark.json` following the
established surface-phrasing-variation pattern (same contract, parenthesization
variations), same `reference_fixed_mm_sha256` across runs. Ports live at
`proofs/python/py-05-intutils/PY05-D01/{buggy,fixed}.mm`; specimen material at
`specimens/python/py-05-intutils/` (source + DEFECTS.json + README).

### Honest field-level provenance note

- `buggy_outcome`/`fixed_outcome` are measured values from the pinned verifier
  binary in THIS design session — unlike vendored rows, which are byte-copied
  producer artifacts. The measurement is real but its provenance differs; a
  future pre-registered baseline lane should re-derive them through the
  standard producer pipeline before they feed a freeze.
- `vacuity_control_outcome`/`vacuity_flag` are deliberately ABSENT: no
  production-semantics vacuity evaluation has been run for these rows, and
  fabricating the fields would be dishonest. The generation runner strips
  outcome keys regardless and never requires them; baseline population is
  pre-registered future work.

## Plan/cohort impact on freeze machinery

- 3 rows added on top of 26 — within machinery expectations: cohort assignment
  is deterministic defect-id round-robin, one additional defect id does not
  break non-emptiness or the no-defect-split invariant.
- As a training(visible) specimen, PY05-D01 lands in training under the
  declared visible-rows rule (false-acceptance ids are the conservative visible
  superset). Confirmatory/held_out composition is unchanged.
- `CORPUS_ROWS` in the generation runner and any iteration-1 baseline inputs
  are NOT modified in this lane: wiring the new rows into a measurement round
  is pre-registered future work requiring its own freeze — this PR is corpus
  design only.
