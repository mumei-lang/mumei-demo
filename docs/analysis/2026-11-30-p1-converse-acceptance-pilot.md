# P1 pilot: converse acceptance clauses (`valid => ok`)

Date: 2026-11-30. Base: `main` at `5267deb` (after #407). Verifier: mumei `0.7.1`, develop `f3f4721`.

This document is analysis only. No contract, port, requirement or specimen changed; every clause below was checked in scratch copies of the ports. It follows candidate P1 of [the post-#405 survivor analysis](2026-11-30-post-405-survivor-ceiling.md).

## 1. Question

**What P1 does.** 79 survivors are guards tightened inside a one-directional contract of the form "every accepted X satisfies P". P1 adds the converse, "every valid X is accepted". That changes what a requirement *means*, so the pilot asks three things before any batch:
1. Does the fixed port satisfy the clause? If it does not, the clause is wrong, or the fixed code over-rejects on purpose.
2. Is the clause consistent with the native fixed code at the domain boundary?
3. Does it kill the survivors without disturbing the buggy verdict?

## 2. Pilot (2 specimens)

The two pilot cases are the ones whose requirement sentence already names a closed acceptance domain.

| Case | Requirement | Added clause |
|---|---|---|
| TS01-D07 | "Every accepted priority is a number from 1 to 5; a missing priority defaults to 3." | `(missing == false && numeric && value >= 1 && value <= 5) => result.ok` |
| TS03-D09 | "A discount is between 0% and 100%, so a discounted amount is never negative or above the original." | `(percent >= 0 && percent <= 100) => result.ok` |

The clause is conjoined to the existing `ensures`.

### 2.1 Verdicts

| Case | fixed | buggy | Mutants killed by the clause | Mutants that still survive |
|---|---|---|---|---|
| TS01-D07 | proven | refuted | 3: `value < 1`→`<= 1`, `1`→`2`, `value > 5`→`>= 5` | 1: rejection payload `0`→`1` |
| TS03-D09 | proven | refuted | 3: `percent >= 0`→`> 0`, `0`→`1`, `percent <= 100`→`< 100` | 2: rejection payload; `/ 100`→`/ 101` (success arithmetic, P3) |

In both cases, every mutant that main already kills is still refuted.

### 2.2 Native consistency

- **TS01-D07: measured.** I ran the native driver through `run_boundary_replay.run_boundaries` with the strengthened `ensures`. Seven inputs were used: value 0, 1, 3, 5 and 6; `missing`; and a non-numeric value. All seven classify as `admits`. The native code accepts exactly 1–5, defaults a missing priority to 3, and rejects non-numeric input.
- **TS03-D09: by source, not measured.** The boundary driver has no entry point for `ts-03-invoice-cli`: the module `board.ts` is not found. In `fixed.patch`, `applyDiscount` throws exactly when `!(percent >= 0 && percent <= 100)`, so the native code accepts the whole closed range. A batch must add a ts-03 boundary driver before adopting this clause.

**Pilot result: both succeed.** The kills are +6. Applied alone, the score becomes 170/317 = 53.6%. Together with P0 (2 equivalents leave the denominator), it is 170/315 = 54.0%.

## 3. Exclusion criteria for a batch

A converse clause is admissible only if **all** of these hold:

- **E1 – domain is named.** The requirement sentence names the acceptance domain, for example a closed range or an explicit condition. A domain inferred from the code does not count.
- **E2 – native-consistent.** The native fixed code accepts exactly that domain. This is shown by boundary replay at both edges; a source citation is acceptable only where no driver exists, and must be recorded as such.
- **E3 – not a safety guard.** The requirement is not a safety bound where conservative over-rejection is acceptable behaviour, such as overflow, slot width, non-negativity or capacity. Rejecting `INT32_MAX` exactly is not a violation of "never past the int32 maximum".
- **E4 – no "only"/"either-or" wording.** The requirement is not phrased with "only …" or "either … or reverts". That wording deliberately leaves rejection open.
- **E5 – no extra arithmetic.** The clause brings in no arithmetic the requirement does not state, such as transfer fees or price formulas. Those belong to P2/P3.

## 4. Batch proposal (for the parent's go/no-go; not implemented)

The table classifies all 54 non-transfer guard survivors by the criteria above.

| Tier | Cases (guard survivors) | Survivors | Status |
|---|---|---:|---|
| **A: domain named; pilot verified** | TS01-D07 (3), TS03-D09 (3) | 6 | ready; TS03-D09 needs a ts-03 boundary driver (E2) |
| **B: rejection condition named; converse needs an "iff" reading** | GO01-D07 (2, "negative limit is rejected"), GO02-D03 (2, "negative -top is rejected"), PY03-D05 (4, offset window), RS02-D01 (2, "fewer than two words is rejected"), RS01-D07 (1, "with queued transfers cannot be closed"), TS03-D04 (1, "every accepted line item has a positive quantity") | ≤ 12 | policy question: may "X is rejected" be read as "exactly X is rejected"? Each case needs E2 boundary replay |
| **Excluded: safety guard (E3)** | GO01-D02 (5), GO01-D03 (3), RS02-D05 (4), RS03-D04 (4), SOL02-D08 (3), PY02-D08 (7), PY04-D10 (1), RS01-D12 (1), SOL03-D02 (1) | 29 | conservative rejection is acceptable behaviour under the requirement |
| **Excluded: "only"/"either-or" (E4)** | SOL01-D02 (1), SOL01-D08 (2) | 3 | the requirement deliberately allows rejection |
| **Excluded: not an acceptance guard** | GO02-D01 (2, index clamp), SOL03-D01 (2, the `rate == 0` short-cut inside the reward formula) | 4 | belongs to P3, or out of reach |
| **Total** | | **54** | |

**Recommendation.**
- **Adopt Tier A as a 2-case batch.** It needs a ts-03 boundary driver first, so that TS03-D09 is native-checked by measurement rather than by source.
- **Decide Tier B as a policy question first.** If "X is rejected" may be read as "exactly X is rejected", run the same pilot procedure per case: fixed proven, buggy refuted, boundary replay `admits` at both edges.
- **Do not apply P1 to the excluded rows.** Doing so would change what the specimen's requirement means.

Upper bounds: Tier A+B with P0 gives at most 182/315 = 57.8%. The Tier B count is not measured.

## 5. Limitations

- The pilot used scratch copies of the ports and the committed mutant set. A real batch changes `case_hash`, so it re-opens the LLM-arm re-sample manifest (as #405 did).
- The TS03-D09 native check is a source citation, not a replay (§2.2).
- The integer model ignores `NaN` and fractional percentages. The native code rejects `NaN`, because the comparisons are false. Fractional percentages are outside the port's integer domain.
