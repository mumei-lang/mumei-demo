# ACT actor-path clauses and native rejection clauses

## Result

The starting mutation inventory on `origin/main` was 277 killed, 13 survived,
and 30 equivalent. The nine ACT and none cases below killed exactly the 13
survivors, with all 320 mutant identities unchanged and no other outcome
transitions. The final score is 290/290 non-equivalent mutants (100%).

The fixed ports are proven and the buggy ports refuted for all 71 cases by f3.
No LLM calls were made. The pending LLM-arm manifest covers 81 rows: three arms
(`llm`, `mumei-llm`, and `llm-contract`) × three runs × nine changed cases.
Keyless re-verification refreshed 27 recorded `mumei-llm` case rows. Under the
new contracts, PY02-D08 fixed runs 1–3 and SOL02-D08 buggy run 2 now refute;
the archived pending samples were not resampled.

## Native reverts and ghost mapping

The boundary drivers encode a native revert using the port's failure value:
`false` for boolean results and the unchanged `current` value for the two fee
setters. The driver records that value even when Foundry observes a revert.
The contract need not make a demand on every failure path; the eight rows
marked `unconstrained` below are pass-kind rows that the contract permits.

Ghost parameters are used only to guard acceptance demands. Each ghost that
remains has an isolating native revert row with its other relevant conditions
satisfied:

| Ghost | Isolating native row | Native observation and port value |
|---|---|---|
| SOL01-D06 `native_max_fee` | `port_max_fee_exceeds_native` (`false`) | Reverts; `current = 250`; unconstrained |
| SOL02-D06 `auction_active` | `nonhighest_positive_ended` (`false`) | Reverts; `false`; unconstrained |
| SOL02-D07 `seller_valid` | `invalid_seller` (`false`) | Reverts; `false`; unconstrained |
| SOL02-D07 `duration_valid` | `invalid_duration` (`false`) | Reverts; `false`; unconstrained |
| SOL02-D07 `increment_valid` | `invalid_increment` (`false`) | Reverts; `false`; unconstrained |
| SOL03-D03 `reward_funded` | `owner_underfunded` (`false`, positive rate) | Reverts; `false`; unconstrained |
| SOL03-D03 `rate_positive` | `owner_zero_rate` (`false`, funded) | Reverts; `false`; unconstrained |

SOL03-D03 does not retain an `active_period` ghost: the `owner_active_period`
row succeeds natively. SOL01-D05 needs no recipient-validity ghost; the
owner's zero-address revert maps to `current`, while a named nonzero recipient
is accepted.

## Native boundary results

Every row below was replayed against native code and checked against the
conjoined port contract. `Admits` includes the unconstrained pass kind.

| Case | Boundary input → native result | Contract |
|---|---|---|
| SOL01-D05 | `owner_zero_recipient` → revert, current 123; `owner_nonzero_recipient` → 51966; `nonowner_nonzero_recipient` → revert, current 123 | all admit |
| SOL01-D06 | `owner_at_max_fee` → 1000; `owner_sender_nonowner_origin` → 1000; `owner_above_max_fee` → revert, current 250; `owner_origin_nonowner_sender` → revert, current 250; `port_max_fee_exceeds_native` → revert, current 250 | first two and origin/nonowner row admit; the two owner rejection rows are unconstrained |
| SOL02-D06 | `nonhighest_positive_active` → true; `nonhighest_zero_active` → revert, false; `highest_positive_active` → revert, false; `nonhighest_positive_ended` → revert, false | first three admit; ended-auction row is unconstrained |
| SOL02-D07 | `deployer_valid_first_init` → true; `deployer_second_init` → revert, false; `invalid_seller`, `invalid_duration`, `invalid_increment` → revert, false; `nondeployer` → revert, false | valid, second-init, and nondeployer rows admit; three invalid precondition rows are unconstrained |
| SOL03-D03 | `owner_zero_duration` → revert, false; `owner_funded_duration_one` → true; `owner_underfunded` and `owner_zero_rate` → revert, false; `owner_active_period` → true; `nonowner_funded` → revert, false | zero-duration, funded, active-period, and nonowner rows admit; underfunded and zero-rate rows are unconstrained |
| GO01-D02 | `exact_int32_max` → HTTP 200/ok; `invalid_request` → 400/not ok; `missing_sku` → 404/not ok; `zero_packs` and `zero_per_pack` → 400/not ok; `one_above_int32_max` → 409/not ok | all admit |
| GO01-D03 | `ordinary_success` → 200, stock 103/reserved 2; `stock_wraps_int32` → 200, stock INT32_MIN/reserved 0; `nonwrapping_int32_max_edge` → 200, stock INT32_MAX; `invalid_request` → 400/not ok; `missing_sku` → 404/not ok; `zero_qty` → 400/not ok; `reserved_one_below_qty` → 409/not ok; `qty_above_int32` → 400/not ok | all admit |
| PY02-D08 | `zero_duration` and `negative_hours_zero_minutes` → rejected; `one_minute` → 1; `one_hour` → 60; `maximum_tokens` → 699939; `hour_token_too_wide` and `minute_token_too_wide` → rejected | all admit |
| SOL02-D08 | `duration_equals_maximum` → accepted, 1731536000; wrong caller, invalid increment, invalid max duration, duration above maximum, and `zero_duration` → revert with `{ok:false,value:0}` | all admit |

The five none survivors were not a native ceiling: native code rejects each
newly accepted boundary input. The zero-pack and zero-per-pack restocks, zero
quantity release, negative duration tokens, and zero auction duration are
rejected natively, so stating those rejections is aligned with observed
behavior.

## Mutation transitions

Exactly these 13 survivors changed from survived to killed; no other mutant
outcome changed:

| Case | Newly killed mutants |
|---|---|
| GO01-D02 | `@25 <=→<`, `@42 <=→<` |
| GO01-D03 | `@23 <=→<` |
| PY02-D08 | `@29 ||→&&` |
| SOL01-D05 | `@63 ==→!=`, `@66 0→1` |
| SOL01-D06 | `@42 <=→<` |
| SOL02-D06 | `@54 >→>=`, `@56 0→1` |
| SOL02-D07 | `@76 ==→!=` |
| SOL02-D08 | `@28 >→>=` |
| SOL03-D03 | `@63 >→>=`, `@65 0→1` |

Score trajectory: **277/290 → 290/290**.

## Machine-TV and evidence

Current mumei `develop` was built at
`e45af4c499425de8159a4faed585a51de5a27cb8`. Both runs covered 71 cases with
all buggy ports refuted. Run 1 matched 71/71 pins. Run 2 flipped only
TS02-D05 fixed from pinned `accepted` to `inconclusive`; its aggregate was 57
accepted / 2 inconclusive instead of 58 / 1. This is the known runner-sensitive
flip, and no pins were edited.

Boundary replay passed 221/221 inputs. Native replay agreed on all 71/71
reference inputs and was regenerated for 244 witnesses and 426 ports.
Non-target per-case proof certificates were left untouched; only the nine
target directories contain per-case certificate changes. Shared replay
templates and aggregate reports were regenerated.
