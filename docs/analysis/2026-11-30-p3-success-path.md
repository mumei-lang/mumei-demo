# P3 success-path value clauses

P3 pins one success-path value on the 20 survivors identified in
`2026-11-30-p2-p3-lever-sizing.md`. The 13 clauses below were added to both
ports' existing `ensures`; bodies, `requires`, and specimens were unchanged.
For each case, f3 (`f3f4721`) proved the fixed port and refuted the buggy port.

| Case | Added value clause | Native alignment |
|---|---|---|
| GO01-D03 | `(result.ok && stock + qty <= 2147483647) => (result.stock == stock + qty && result.reserved == reserved - qty)` | Exact on the non-wrapping int32 success path. The old clause mismatched when `stock=1` and `qty=INT32_MAX`: native wraps the new stock to `INT32_MIN`, while mathematical addition gives `2147483648`. The new antecedent excludes that wrap. |
| GO02-D01 | `((n > 0 && n <= 92233720368547757 && pct >= 1) => result == (n * pct + 99) / 100 - 1) && ((n > 0 && pct == 0) => result == 0)` | Bounds the fixed port's `n*pct+99` to the signed-i64-safe range for `pct <= 100`. The previous literal clause departed from its pin because, at `n=92233720368547758,pct=100`, the addition wraps to `-9223372036854775717`; truncating division yields `-92233720368547757`, then subtracting one yields `-92233720368547758`, before the body clamps. The bound is `floor((2^63-1-99)/100)=92233720368547757` (remainder 8). The boundary driver uses a non-allocating Go probe of the source rank/clamp expression with an implicit sorted sequence; materializing a slice of this length is impossible. |
| PY02-D08 | `result.ok => result.value == hours * 60 + minutes` | The accepted Python duration is exactly the stated unbounded-integer sum. |
| SOL01-D03 | `total_shares > 0 => result == total_assets * 1000000000000000000 / total_shares` | Solidity integer division rounds down. `7/3` scaled by 1e18 produced `2333333333333333333`; `4/2` produced `2000000000000000000`. A `10^12 * 1e18` intermediate exceeded i64 while native uint256 arithmetic still returned `1e18`. |
| SOL01-D07 | `result.ok => result.owed == 0` | A completed fee payment clears the owed amount; rejected payment and zero-fee rows retain the existing behavior without a new demand. |
| SOL02-D11 | `(has_previous && same_bidder) => (result.bid_of == new_bid && result.pending == prev_pending + prev_bid_of)` | On a same-bidder rebid, the new bid is stored and the prior bid is added to pending returns. Different bidders and first bids are not overconstrained. |
| SOL03-D01 | `supply > 0 => result == stored + dt * rate * 1000000000000000000 / supply` | Solidity fixed-point division floors. `dt=1,rate=1,supply=3` produced `333333333333333333`; exact division produced `1e18+5`; a `2e19` intermediate remained valid natively. |
| SOL03-D02 | `result.ok => result.value == rewards + bal * (rpt - paid) / 1000000000000000000` | Solidity integer division floors: a non-dividing case produced 5, an exact division produced 5, and a `10^12` balance intermediate produced 23. The `rpt < paid` case reverts and makes no success-path demand. |
| SOL03-D08 | `result.ok => result.owed == 0` | A completed claim leaves no rewards owed; failed-transfer and zero-amount rows remain consistent with the existing result shape. |
| TS01-D12 | `(((page - 1) * size < n && page * size > n) => result == n - (page - 1) * size) && (((page - 1) * size >= n) => result == 0)` | The measured full page, partial final page, past-end page, and empty-list results match the native slicing behavior. |
| TS02-D05 | `(now - created_at) < 86400 => result == clicks` | On the creation day, the native branch returns the click count. At 86,399 seconds the demanded value matches; at 86,400 seconds the antecedent is false and native still returns 5. The prior two-day result `2.5` is not representable by this integer port and was omitted from the final boundary fixture. |
| TS03-D03 | `(net > 0 && (tax * 100) % net == 0 && tax * 100 <= 9007199254740991 && tax * 100 >= (0 - 9007199254740991)) => result == tax * 100 / net` | The old integer equation contradicted JavaScript for `(tax,net)=(1,3)`: native returns `33.33333333333333`, not 33. The narrowed clause demands only exact quotients whose numerator is within JS's safe-integer range. Exact and safe-edge rows match; the fractional row is unconstrained. |
| TS03-D09 | `(result.ok && (amount * percent) % 100 == 0 && amount * percent <= 9007199254740991 && amount * percent >= (0 - 9007199254740991)) => result.value == amount - amount * percent / 100` | The old equation contradicted JavaScript for `(amount,percent)=(1,50)`: native returns `0.5`, not integer result 1. The new guard demands only whole discounts with a safe product. Exact and safe-edge rows match. The fractional native result is not representable by the integer port and was omitted from the final boundary fixture. |

The `%` operator was checked with a negative-remainder proof (`-1 % 100 == -1`)
before using it in the narrowed clauses.

## Boundary evidence

The final replay measured **196 inputs across the repository**, all passing:
every row classified as `admits` or `unconstrained`. The 63 P3 rows are
summarized below; the remaining rows belong to the previously measured P1x
cases. “Unconstrained” means the port has no value demand for that input; it is
not a claim that the native output was an integer.

| Case | P3 rows | Measured edge/result |
|---|---:|---|
| GO01-D03 | 8 | Int32 max success edge admits; the one-over addition wraps natively and is unconstrained. Invalid request, missing SKU, zero quantity, insufficient reserve, and out-of-range quantity make no success-path demand. |
| GO02-D01 | 6 | Ordinary, zero-percent, and exact-percent rows admit. At the safe i64 edge the virtual native rank is `n-1`; one over the edge is unconstrained. |
| PY02-D08 | 6 | Accepted minute/hour cases match `hours*60+minutes`; invalid limits reject. |
| SOL01-D03 | 3 | Non-dividing floor, exact division, and large-intermediate cases admit. |
| SOL01-D07 | 3 | Successful fee payment gives `owed=0`; failed and zero-fee paths match. |
| SOL02-D11 | 3 | Same bidder gets the new bid and prior bid pending; the other antecedent sides match. |
| SOL03-D01 | 4 | Non-dividing, exact, large-intermediate, and zero-supply rows match. |
| SOL03-D02 | 6 | Non-dividing, exact, large-intermediate, equal paid/rpt, and reverting rows match. |
| SOL03-D08 | 3 | Successful claim gives `owed=0`; failed and zero-amount rows match. |
| TS01-D12 | 4 | Full page, partial final page, past-end page, and empty list match. |
| TS02-D05 | 2 | 86,399- and 86,400-second edges match; the unrepresentable 2.5 result is omitted. |
| TS03-D03 | 6 | The old fractional quotient is unconstrained; exact division and safe-integer edges admit; over-safe and zero-net rows make no new demand. |
| TS03-D09 | 9 | Exact discount and safe-integer edges admit; the fractional native result is omitted as unrepresentable; invalid percentages reject. |

## Mutation conservation

All 320 mutant identities remained unchanged. Exactly 20 mutants moved from
survived to killed, with no other outcome transitions:

| Case | Newly killed mutants |
|---|---|
| GO01-D03 | arithmetic `@223 +→-`, `@249 -→+` |
| GO02-D01 | arithmetic `@59 +→-`, `@116 -→+` |
| PY02-D08 | constant `@191 60→61` |
| SOL01-D03 | constant `@83 1000000000000000000→1000000000000000001` |
| SOL01-D07 | constants `@55 0→1`, `@107 0→1` |
| SOL02-D11 | arithmetic `@111 +→-` |
| SOL03-D01 | relational `@24 ==→!=`; constant `@27 0→1`; arithmetic `@69 +→-`; constant `@83 1000000000000000000→1000000000000000001` |
| SOL03-D02 | arithmetic `@119 -→+`; constant `@129 1000000000000000000→1000000000000000001` |
| SOL03-D08 | constant `@58 0→1` |
| TS01-D12 | constant `@36 1→2` |
| TS02-D05 | constant `@62 1→2` |
| TS03-D03 | constant `@47 100→101` |
| TS03-D09 | constant `@149 100→101` |

The score moves from the main baseline **257/290** to **277/290 (95.5%)**.
The remaining 13 survivors are the expected **8 ACT** and **5 none** cases.

Machine-TV using the dev1588 binary matched **71/71 pins**. GO02-D01 returned to
its pinned fixed outcome (`inconclusive`); pins were not edited. The fixed
native totals were 57 accepted, 10 source-recheck-refuted, 2 source-outside-
profile, and 2 inconclusive. The two source-outside-profile cases remain
PY01-D08 and PY02-D05.
