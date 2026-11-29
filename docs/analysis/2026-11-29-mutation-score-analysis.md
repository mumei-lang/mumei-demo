# Mutation score analysis: python 31% decomposition and strengthening opportunities

Date: 2026-11-29. Verifier: mumei 0.7.1 at `9a1ab6b4`. Requested as a Wave 1 follow-up (issue #1514).

## 1. Re-measurement: zero drift across verifier versions

Full re-run of `scripts/run_mutation_control.py` (341 mutants, 71 fixed ports) with the current verifier:

| | mutants | killed | survived | score |
|---|---:|---:|---:|---:|
| committed (mumei 0.6.23, 2026-11-03) | 341 | 154 | 187 | 45.2% |
| re-measured (mumei 0.7.1, 2026-11-29) | 341 | 154 | 187 | 45.2% |

Per-mutant outcome diff: **none — all 341 outcomes identical** across the two verifier versions. Per-language scores unchanged: python 31% (27/87), go 43%, rust 39%, typescript 71%, solidity 42%. The mutation control is fully reproducible; the committed artifact was regenerated during measurement and byte-compatible outcomes confirm no verifier regression affected contract rigor.

## 2. Python survivor classification (60 survivors)

Survivors concentrate heavily: **44 of 60 in four cases** — PY03-D06 (12/12), PY03-D01 (11/12), PY02-D08 (11/13), PY03-D02 (10/12). Each survivor was classified against its case's stated requirement (`contract.json`) and formal `ensures`:

### Category A — requirement-strength ceiling (by design, ~50 of 60)

The benchmark states **one partial property per contract**. Any mutant in behavior outside that property is unkillable no matter how the contract is written, unless the requirement itself is redesigned:

- **transfer family (PY03-D01/D02/D06, 33 survivors)**: requirements pin only partial properties — "successful transfer implies positive amount", "sender never negative", "failed transfer changes no balance". Mutants in the success-path arithmetic (`src - amount - 25`, fee constants) and in guard-tightening directions (rejecting *more* inputs) never violate these one-directional properties.
- **parse_duration (PY02-D08, 11 survivors)**: requirement is only "every accepted duration is positive" — nothing pins which inputs are accepted or the value computation.
- **error-payload constants (PY01-D10, PY02-D04, PY03-D03, PY03-D05 partial)**: `Parsed{ok: false, value: 0}` → `value: 1` mutants survive because no contract constrains the payload of a rejection.

### Category B — genuine contract gaps (ensures weaker than its own requirement, 2-4 of 60)

- **PY01-D08 subcategory (2 survivors)**: requirement says "returns the part after the first `:`" — full behavior — but the ensures covers only `n == 1`. The `n >= 2` branch is entirely unconstrained.
- **PY02-D05 overtime_minutes (1 of 3 survivors)**: requirement says overtime **is the sum** (equality), but the ensures only lower-bounds the result. The `let extra = 0` → `1` initialization mutant survives because a lower bound cannot detect additive inflation. Killing it requires expressing the sum equality, which the current spec language cannot encode over an array fold — a spec-language expressiveness gap, not just a contract edit.

### Category C — true equivalent mutants (unkillable by any contract, ~4-6 of 60)

- PY03-D05 page `offset > n` → `offset >= n` at the window clamp: when `offset == n` both branches yield `start == n` — behaviorally identical.
- PY02-D05 `daily[i] > threshold` → `>=`: the equality case contributes `daily[i] - threshold == 0` either way — behaviorally identical.
- These are correct survivors; they inflate the denominator and cap the achievable score below 100% even with perfect contracts.

## 3. Verified experiment: PY01-D08 strengthening works but cascades

The category-B gap was experimentally validated (not committed):

1. Strengthened ensures to `(n == 1 => result == label) && (n >= 2 => result == parts[1])` in both `fixed.mm` and `buggy.mm` — the exact behavior the requirement already states.
2. Fixed port still proves; buggy port still refuted (strengthening is monotonic — it cannot un-refute a defect).
3. Mutation re-run: both survivors killed. Overall 45.2% → 45.7%, python 31% → 33%.

**Why this is not committed here**: the contract text is hashed into `case_hash`/`source_hash`, which keys at least five committed evidence artifacts — `proofs/results/mumei.json`, the two LLM contract-bench results, `proofs/native_replay.json`, and the regression/adversarial gates. Only `run_contract_bench.py` and `run_mutation_control.py` support `--only` merge re-runs; native replay and the regression gate would need full re-certification. Re-certifying five artifact pipelines to gain 2 mutant kills (+0.5 points) is disproportionate as a standalone PR.

## 4. Recommendations

1. **Batch contract strengthening into one re-certification PR** rather than piecemeal: strengthen PY01-D08 (validated above) plus the transfer family's success-path equations (`result.ok => result.src == src - amount - 25 && ...`). The transfer lever is the large one — roughly 25+ of the 33 transfer survivors are success-path arithmetic/guard mutants that a complete functional contract kills. But note this **exceeds the stated one-requirement-per-contract benchmark design** and is therefore a benchmark design decision, not a contract bug fix.
2. **Spec-language expressiveness**: array-fold equality (needed for PY02-D05-style sum contracts) is currently inexpressible in ensures; worth a mumei-core feature assessment before strengthening accumulator contracts.
3. **Score interpretation caveat for consumers**: mutation score here measures *contract coverage of the body*, not verifier quality. The MUTATION.md header already says this; any consumer-facing citation of "45%" should carry the caveat that typescript's 71% vs python's 31% reflects contract-writing style per language port, not per-language verifier rigor — the verifier is identical.
4. **Optional hygiene**: commit the refreshed `proofs/mutation.json` (verifier 0.7.1 metadata) so the committed artifact names the current verifier; outcomes are identical so this is metadata-only.

## 5. What was not done

- No contract changes committed (cascade cost, section 3).
- go/rust/solidity survivors not yet classified per-case; typescript at 71% suggests the ceiling is mostly contract style. A cross-language classification using this report's category scheme is a cheap follow-up if a strengthening batch is approved.
