# Post-#405 survivor analysis and next-batch candidates

Date: 2026-11-30. Base: `main` at `e0959c1` (after #405). Verifier: mumei `0.7.1`, develop `f3f4721`.

Input: the committed `proofs/mutation.json`. It has 345 mutants: 164 killed, 153 survived, 28 machine-proven equivalent. The score is 164/317 = 51.7%.

This document is analysis only: no contract, port or requirement changed. It updates [the cross-language survivor classification](2026-11-30-cross-language-survivor-classification.md) for the post-#405 state, now covering all five languages, and answers four questions:
1. Which survivors could be killed by writing the contract the requirement already states?
2. Is any spec-language expression missing?
3. Which rows sit at the ceiling of a one-directional `ok => P` contract?
4. What would a next batch contain?

## 1. Method

1. **Mechanical oracle.** The oracle from Appendix A of the classification doc was re-run on all 153 survivors: `port_fidelity.output_equivalence(..., variant="fixed")`, 120 s per mutant, same binary.
   - Result: 120 `diverged`, 33 `inconclusive`, 0 `matched`.
   - 0 `matched` is expected, because the #395 probe already removes proven-equivalent mutants from the pool.
2. **Shape buckets.** Each mutant was bucketed by where the mutation lands in the fixed body:
   - an `ok: false` payload literal;
   - inside an `if` condition (guard);
   - in the success-path value (arithmetic);
   - in a different actor's branch (owner, deployer or non-highest-bidder paths of access-control cases).

   PY01-D08 is handled separately (§2.4).
3. **Hand check against the requirement.** Every case's `contract.json` requirement and its `ensures` were read side by side, to decide whether the requirement *states* the behaviour the mutant breaks.

## 2. Results

| Bucket | Survivors | Killable under the current requirement text? | What would kill it |
|---|---:|---|---|
| A-payload: `ok: false` payload `0`→`1` | 25 | no (structural) | nothing. The native code raises or returns an error and has no payload; the difference is an artefact of the `Parsed { ok, value }` encoding |
| C-hand: PY01-D08 `substr` length `-`→`+` | 2 | no (equivalent) | nothing. `substr` clamps its length at the end of the string, so both mutants return the same `Str` |
| A-guard: guard tightening inside `ok => P` | 54 | no | a converse acceptance clause (`valid input => ok`) |
| A-guard, transfer families | 25 | no | the same, for the transfer guards |
| A-success-arith: success-path value | 16 | no | a functional clause pinning the success value |
| A-success-arith, transfer families | 23 | no | a functional clause pinning the post-transfer balances |
| A-other-actor | 8 | no | a clause about the owner/deployer path, which the access-control requirement does not mention |
| **B: requirement states it, `ensures` lacks it** | **0** | — | — |
| **Total** | **153** | | |

"Transfer families" means PY03-D01/D02/D06 and RS01-D03/D06. These share one transfer body, with a one-directional requirement each.

Per case (survivors):

| Case | Surv. | Buckets |
|---|---:|---|
| GO01-D02 | 5 | guard 5 |
| GO01-D03 | 5 | guard 3, success 2 (`stock ± qty`) |
| GO01-D07 | 3 | guard 2 (`limit < 0` → reject 0 too), payload 1 |
| GO02-D01 | 2 | guard 2 (index-clamp arithmetic) |
| GO02-D03 | 3 | guard 2, payload 1 |
| PY01-D08 | 2 | C-hand 2 |
| PY01-D10, PY02-D04, PY03-D03, RS01-D04, RS01-D05, RS03-D02, RS03-D03, TS02-D11 | 1 each | payload |
| PY02-D08 | 10 | guard 7, payload 2, success 1 (`hours * 60` → `61` in the value) |
| PY03-D01 / D02 / D06 | 11 / 10 / 12 | transfer: guard 5 / 5 / 6, success 6 / 5 / 6 |
| PY03-D05 | 5 | guard 4, payload 1 |
| PY04-D10 | 2 | guard 1, payload 1 |
| RS01-D03 / D06 | 7 / 8 | transfer: guard 4 / 5, success 3 / 3 |
| RS01-D07, RS01-D12 | 1 each | guard |
| RS02-D01 | 3 | guard 2, payload 1 |
| RS02-D05, RS03-D04 | 5 each | guard 4 (overflow guard tightening), payload 1 |
| SOL01-D02 | 2 | guard 1 (`allowed >= amount` → `>`), payload 1 |
| SOL01-D03 | 1 | success (share-price scale) |
| SOL01-D05 / D06, SOL02-D06 / D07, SOL03-D03 | 2 / 1 / 2 / 1 / 2 | other actor |
| SOL01-D07 | 2 | success (`owed` on the success path) |
| SOL01-D08 | 4 | guard 2, payload 2 |
| SOL02-D08 | 4 | guard 3, payload 1 |
| SOL02-D11 | 1 | success: the *same-bidder* branch's `pending` |
| SOL03-D01 / D02 | 4 / 4 | guard 2 / 1, success 2 / 2, payload 0 / 1 |
| SOL03-D08 | 1 | success (`owed`) |
| TS01-D07 | 4 | guard 3 (rejects 1 or 5 too), payload 1 |
| TS01-D12 | 1 | success (`page - 1` → `- 2`; changes partial pages only) |
| TS02-D05 | 1 | success (clamp constant) |
| TS03-D03 | 1 | success (`tax * 100` → `101`) |
| TS03-D04 | 2 | guard 1, payload 1 |
| TS03-D09 | 5 | guard 3 (rejects 0 % or 100 %), success 1 (`/ 100` → `/ 101`), payload 1 |

### 2.1 Requirement-stated gaps (question 1)

**No survivor is a category-B gap.** The four B gaps from the classification doc were closed in #405, and in every remaining case the `ensures` already encodes what the requirement sentence states.

Three requirement clauses are still not encoded. None of them separates any current survivor, so adding them would not change the score:
- **PY02-D04:** "accepted rows read the duration from column 3", i.e. `result.ok => result.value == row[3]`.
- **GO01-D07 and GO02-D03:** "a negative limit/top is rejected", i.e. `has_limit && limit < 0 => !result.ok`. The surviving guard mutants reject `0` *as well*, which this clause allows.

They are worth adding only as hygiene, the next time those cases are re-certified for another reason.

### 2.2 Spec-language expressiveness (question 2)

**No new expression is needed.** Excluding the two C-hand mutants, every survivor can be separated by a clause written in the integer, struct and boolean fragment the ports already use. `sum`, `count` and `Str` are not needed for any remaining survivor. The barrier is the requirement text, not the language.

Two tooling limits, not language limits:
- The output-compare oracle is inconclusive on the 25 payload mutants (an abstraction-boundary difference) and on PY01-D08 because the ownership checker rejects the body-level comparison for owned `label`.
- **Correction:** On the main snapshot analyzed here, the #395 probe missed two PY01-D08 equivalences because its body-level comparison triggers an ownership conflict for owned `label`, not because `substr` clamps; the ensures-form probe resolves both misses (see [`2026-11-30-str-probe-ownership.md`](2026-11-30-str-probe-ownership.md)).

### 2.3 One-directional ceiling vs remaining room (question 3)

- **Structural ceiling, 27 mutants (payload 25, C-hand 2).** No contract over the current port encoding can kill these. The payload mutants could only disappear by changing the port encoding, for example by modelling a rejection as a value-free variant. That would also remove them from the denominator.
- **One-directional ceiling, 126 mutants (guard 79, success arithmetic 39, other actor 8).** Every one of these rows has a requirement of the form "every accepted X satisfies P", "a failure changes nothing", or "only the owner can …". All of them sit at the ceiling of `ok => P`, or of its other-actor analogue, *for the requirement as written*.
  - Killing them needs a clause the requirement does not state: a converse acceptance clause, a functional success value, or the owner path.
  - Under the "one contract, one requirement" design, these are not gaps.

**Under the current requirement texts, the mutation lane is at its ceiling.** The only remaining movement within the current design is the 2 C-hand mutants (tooling; §2.2).

## 3. Next-batch candidates (question 4)

Every candidate below **expands a requirement**: it adds a sentence to `contract.json` that the specimen's requirement does not state today. That is a design decision for the parent, not a gap fix. Before adoption, each candidate must also pass native boundary replay, because a converse acceptance clause asserts exactly which inputs the native code accepts.

Kill counts are upper bounds from the bucket counts; they have not been measured.

| Priority | Candidate | Cases | Survivors in reach | Notes |
|---|---|---|---:|---|
| 0 (tooling, no requirement change) | Ensures-form #395 probe for pure `Str` bodies; correction: the miss was the ownership checker, not `substr` clamping | PY01-D08 | 2 → equivalent | denominator shrinks; no contract or hash change |
| 1 | Converse acceptance clauses for single-guard validators: `valid => ok` with the exact accepted domain | TS01-D07, TS03-D04, TS03-D09, PY02-D08, PY03-D05, PY04-D10, RS01-D07, RS01-D12, RS02-D01, RS02-D05, RS03-D04, SOL01-D02, SOL01-D08, SOL02-D08, GO01-D02, GO01-D03, GO01-D07, GO02-D01, GO02-D03, SOL03-D01, SOL03-D02 | ≤ 54 | Many requirements already read naturally as a domain ("a number from 1 to 5", "between 0 % and 100 %"). Each needs a native check of the boundary values |
| 2 | Functional transfer clause: success iff `amount > 0 && dst ok && src >= amount + 25`, with exact post-balances | PY03-D01/D02/D06, RS01-D03/D06 | ≤ 48 | Largest single gain. It merges three requirements into each case, which is exactly what #379 declined to do |
| 3 | Functional success values for non-transfer cases | GO01-D03, PY02-D08, SOL01-D03, SOL01-D07, SOL02-D11 (same-bidder branch), SOL03-D01/D02/D08, TS01-D12, TS02-D05, TS03-D03, TS03-D09 | ≤ 16 | Formula clauses; some need the 1e18 fixed-point scale written out |
| — | Not candidates | payload 25, other actor 8 | 0 | Payload is a port-encoding artefact. The other-actor branches are outside the access-control requirement |

**Recommendation.**
- Take priority 0 first. It is honest denominator hygiene and needs no requirement change.
- Decide on priority 1 as a policy question: may a requirement be read as a domain, "accepted iff in range"? If yes, start with the cases whose sentence already names a closed range: TS01-D07, TS03-D09 and PY02-D08.
- Priorities 2 and 3 change what the benchmark measures. Treat them as a separate benchmark variant, not as gap fixes.

## 4. Limitations

- **Bucketing is mechanical.** The bucket comes from the mutation's position in the body (an `ok: false` payload literal, inside an `if` condition, or elsewhere). The hand check confirmed the B/A judgement per case, but a different reading of a requirement sentence could move a mutant between "stated" and "not stated". This was argued for GO01-D07 "capped" and SOL02-D11 "owed" in the classification doc.
- **The upper bounds in §3 are not measurements.** A converse clause can also be refuted by the native code (the boundary check decides this), and one clause may kill fewer guard mutants than counted, if a tightened guard still matches the stated domain.
- **The oracle compares against the fixed port, not native code.** `inconclusive` rows were bucketed by hand.
- **The per-mutant oracle snapshot is not committed.** It can be regenerated with Appendix A of the classification doc against this base, restricted to `outcome == "survived"`.
