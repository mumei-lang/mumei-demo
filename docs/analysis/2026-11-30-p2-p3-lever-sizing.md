# Remaining-survivor lever sizing (P2/P3)

Date: 2026-11-30. Base: `main` at `72b5766` (after #410 and #417). Verifier: mumei `0.7.1`, develop `f3f4721` (the build recorded in `proofs/mutation.json`).

Input: the committed `proofs/mutation.json`. It has 345 mutants: 177 killed, 138 survived and 30 machine-proven equivalent, for a score of 177/315 = 56.2%.

This document is **analysis only**. No contract, port, requirement or evidence file changed. It replaces the upper-bound estimates in [the post-#405 survivor analysis](2026-11-30-post-405-survivor-ceiling.md) §3 with **measured** counts.

## 1. Method

For every case with a survivor, one candidate clause per lever was written. Each clause was conjoined to the target atom's `ensures` in a scratch copy of the fixed port, and then two things were verified with the same binary and the same 120 s budget as the mutation lane:
1. the **unmutated fixed port**, which must stay `proven`, otherwise the clause is wrong;
2. **every survivor** of that case. `refuted` means the lever kills it.

Results:
- All 71 strengthened fixed ports were `proven`.
- No mutant check was `inconclusive`.
- No survivor was killed by more than one lever, so the levers partition the survivors.

The clauses are listed in Appendix A.

Levers:

| Lever | What the clause states |
|---|---|
| **PAY** | the `ok: false` payload is the fixed port's constant (`result.ok == false => result.value == 0`, etc.) |
| **P1x** | converse acceptance (`domain => result.ok`) on rows excluded from P1 by E1/E3/E4 |
| **P2** | transfer functional equality: acceptance iff the full guard, plus exact post-balances, plus "failure changes nothing" |
| **P3** | success-path value pinned to the fixed formula |
| **ACT** | the owner/deployer/other-bidder path pinned (access-control cases) |

## 2. Results

| Lever | Survivors killed | Score if adopted alone | Requirement change? |
|---|---:|---:|---|
| P2 (transfer functional) | **48** | 225/315 = 71.4% | yes: merges three requirements per transfer case |
| P1x (excluded converse) | 32 | 209/315 = 66.3% | yes: overrides E1/E3/E4 |
| PAY (payload constant) | 25 | 202/315 = 64.1% | yes: a port-encoding convention the native code does not have |
| P3 (success value) | **20** | 197/315 = 62.5% | yes: adds formulas |
| ACT (other actor) | 8 | 185/315 = 58.7% | yes: states the owner path |
| none of the above | 5 | — | — |
| **Total** | **138** | all levers: 310/315 = 98.4% | |

### 2.1 Tier B residue and the wave-2 exclusions (question 1)

**None of the 138 survivors is undetectable or semantically equivalent.** Every equivalence the #395 probe can prove has already left the denominator (30 rows). Each remaining survivor is refuted by some clause that the fixed port satisfies, so each one is a real behaviour change. What keeps them alive is the requirement text, not detectability.

| Group | Survivors | Measured kill | Why it stays excluded |
|---|---:|---:|---|
| Tier B residue, E1: PY03-D05 (`offset >= 0 && limit >= 0 => ok`) | 4 | 4/4 | the requirement names no rejection condition for the window |
| Tier B residue, E3: RS01-D07 (`queued == 0 => result`) | 1 | 1/1 | "cannot be closed" is a prohibition |
| E3 safety guards: GO01-D02 3, GO01-D03 2, PY02-D08 6, PY04-D10 1, RS01-D12 1, RS02-D05 4, RS03-D04 4, SOL02-D08 2, SOL03-D02 1 | 24 | 24/24 | conservative rejection (for example `>= INT32_MAX`) satisfies "never past the maximum" |
| E4 "only"/"either-or": SOL01-D02 1, SOL01-D08 2 | 3 | 3/3 | the wording deliberately leaves rejection open |
| PAY (all 23 cases with an `ok: false` payload constant) | 25 | 25/25 | see below |
| **Uncovered** | **5** | 0 | see below |

- **A weaker contract does detect them, but only by changing what the case measures.** P1x kills all 32 excluded guard survivors. Adopting it would assert that the native code may not over-reject, which the E3/E4 requirements explicitly allow.
- **PAY is the weakest clause that works.** It kills all 25 payload survivors. But the native functions raise or return an error with no payload, so the clause would test the `Parsed { ok, value }` encoding, not the specimen. If these rows should stop counting, the honest option is a **measurement-policy change**: do not mutate `ok: false` payload literals. That removes the rows from the denominator (177/290 = 61.0%) without any contract change. This needs a mutation-policy decision; it is not a contract gap.
- **Five survivors are not killed by any lever:** GO01-D02 @25 and @42, GO01-D03 @23, PY02-D08 @29 and SOL02-D08 @28. They **loosen** a guard to accept one boundary input, such as `packs == 0` or `duration == 0`, and the result for that input still meets the requirement (stock unchanged, end time equal to start). Killing them needs an exact *rejection* clause (`packs == 0 => !result.ok`), which no requirement states. They are at the requirement ceiling in both directions.

### 2.2 P2: transfer functional equality (question 2)

**48 survivors in 5 cases, all killed (48/48).** Each candidate clause has two aspects, and each was measured separately. They partition the 48 exactly:

| Case | Survivors | Acceptance iff full guard | Post-state equality | Requirement today |
|---|---:|---:|---:|---|
| PY03-D01 | 11 | 5 | 6 | "only succeeds for a positive amount" |
| PY03-D02 | 10 | 5 | 5 | "never leaves the sender negative, fee included" |
| PY03-D06 | 12 | 6 | 6 | "a failure changes no balance" |
| RS01-D03 | 7 | 6 | 1 | "only queued for a positive amount" |
| RS01-D06 | 8 | 7 | 1 | "a rejected transfer leaves `spent` unchanged" |
| **Total** | **48** | **29** | **19** | |

- **Missing atom: acceptance.** For example, `amount > 0 && dst_exists && distinct_open && src >= amount + 25 <=> result.ok`.
  - Representative mutants: `@122 ||→&&` (accepts a missing *or* closed destination), `@237 25→26` (rejects an exact-fee balance), `@235 +→-` (accepts `src < amount + 25`).
  - For RS01: `amount > 0 && balance - queued >= amount && spent + amount <= limit <=> result.ok`. Representative mutants: `@96 -→+` (ignores queued funds), `@217 -→+` (wrong remaining allowance).
- **Missing atom: post-state.** For example, `result.ok => (src' == src - amount - 25 && dst' == dst + amount && house' == house + 25)`.
  - Representative mutants: `@394 +→-` (the house *loses* the fee), `@371 +→-` (the destination is debited), `@358 25→26` (a wrong fee).
  - For RS01: `result.ok => spent' == spent + amount`, with representative mutant `@314 +→-`.
- **Why the current contracts miss them.** Each case states one of the three requirements, and each mutant breaks a *different* one. PY03-D01, for example, only states the amount clause, so a fee mutant survives there and dies only in a case whose requirement covers the fee.
  - P2 merges the three requirements into each case. That is the "one contract, one requirement" design that #379 declined.
  - An alternative with the same 48 kills and no merge is one new **functional transfer case** per specimen, whose requirement is the full transfer rule. It needs its own buggy/fixed pair, and the native boundary replay must cover the fee edge (`src == amount + 25`).

### 2.3 P3: success-path value (question 3)

**20 survivors in 13 cases, all killed (20/20).**

| Case | Killed | Clause aspect | Representative mutant |
|---|---:|---|---|
| SOL03-D01 | 4 | `supply > 0 => result == stored + dt*rate*1e18/supply` | `@24 ==→!=` (the `rate == 0` short-cut becomes `rate != 0`) |
| GO01-D03 | 2 | `ok => stock' == stock + qty && reserved' == reserved - qty` | `@223 +→-` |
| GO02-D01 | 2 | percentile index `= ceil(n*pct/100) - 1`, `0` at `pct == 0` | `@59 +99→-99` |
| SOL01-D07 | 2 | `ok => owed == 0` | `@55 0→1` |
| SOL03-D02 | 2 | `ok => value == rewards + bal*(rpt-paid)/1e18` | `@129 1e18→1e18+1` |
| PY02-D08, SOL01-D03, SOL02-D11, SOL03-D08, TS01-D12, TS02-D05, TS03-D03, TS03-D09 | 1 each | the formula, or the same-bidder `pending`/`owed` | `@191 60→61`, `@47 100→101`, `@36 page-1→page-2` |

- **Not every P3 clause is a formula.** `SOL01-D07` and `SOL03-D08` (`owed == 0` on success) and `TS02-D05` (creation day ⇒ `clicks`) are single-value pins. They need no arithmetic beyond the requirement.
- **Fixed-point formulas.** SOL01-D03, SOL03-D01 and SOL03-D02 pin the port's `i64` reading of a `uint256` fixed-point formula. Before adoption, a native boundary replay must confirm that the rounding matches.

### 2.4 Other actor (ACT)

**8 survivors in 5 cases, all killed (8/8):** SOL01-D05 2, SOL01-D06 1, SOL02-D06 2, SOL02-D07 1, SOL03-D03 2. Each clause pins what the *permitted* actor's call does. For example, `(is_owner && who != 0) => result == who`. The requirements only state what non-owners cannot do.

## 3. Implications for prioritisation

- **P2 is the largest single lever (48).** Its cost is design rather than verification: either merge requirements, or add functional transfer cases.
- **P3 is the cheapest per kill (20 in 13 cases).** Every fixed port stays proven. Each clause is local, but each one adds a formula the requirement does not state (E5), and the three fixed-point cases need native rounding checks.
- **PAY (25) is better handled as a mutation-policy decision** (excluding payload literals) than as contracts.
- **P1x (32) and ACT (8) re-open the exclusions** that were made deliberately (E1/E3/E4, access-control scope).
- **5 survivors remain under every lever.**

## 4. Limitations

- **Native consistency is not measured.** These are scratch checks against the fixed **port**. Adopting any clause requires the E2 step (native boundary replay) per case, as in Tier A/B. A clause can be port-proven yet native-refuted.
- **One clause per lever per case.** A differently worded clause could kill a different subset, but no survivor is left that the levers could split further: 133 are killed, and the 5 uncovered ones need a rejection clause.
- **Projected scores assume no other outcome changes.** A real batch changes `case_hash`, which re-opens the LLM-arm re-sample (manifest) and the derived evidence, as in #405/#409/#410.
- **The raw results are not committed.** The per-mutant results are reproducible from Appendix A: conjoin each clause to the fixed port's last `ensures` and verify each survivor with `--mumei-bin` at `f3f4721`.

## Appendix A. Clauses measured

`NZ` stands for `result.ok == false => result.value == 0`. `E18` stands for `1000000000000000000`.

| Case | Lever | Clause |
|---|---|---|
| GO01-D02 | P1x | `(packs > 0 && per_pack > 0 && stock + packs * per_pack <= 2147483647) => result.ok` |
| GO01-D03 | P1x | `(qty > 0 && reserved >= qty) => result.ok` |
| GO01-D03 | P3 | `result.ok => (result.stock == stock + qty && result.reserved == reserved - qty)` |
| GO02-D01 | P3 | `((n > 0 && pct >= 1) => result == (n * pct + 99) / 100 - 1) && ((n > 0 && pct == 0) => result == 0)` |
| PY02-D08 | P1x | `(hours >= 0 && minutes >= 0 && hours * 60 + minutes > 0) => result.ok` |
| PY02-D08 | P3 | `result.ok => result.value == hours * 60 + minutes` |
| PY03-D01/D02/D06 | P2 | `(result.ok => A) && (A => result.ok) && (result.ok => (result.src == src - amount - 25 && result.dst == dst + amount && result.house == house + 25)) && (result.ok == false => (result.src == src && result.dst == dst && result.house == house))`, with `A = (amount > 0 && dst_exists && distinct_open && src >= amount + 25)` |
| RS01-D03/D06 | P2 | `(result.ok => A) && (A => result.ok) && (result.ok => result.spent == spent + amount) && (result.ok == false => result.spent == spent)`, with `A = (amount > 0 && balance - queued >= amount && spent + amount <= limit)` |
| PY03-D03 | PAY | `result.ok == false => result.moved == 0` |
| PY03-D05 | PAY / P1x | `result.ok == false => result.start == 0` / `(offset >= 0 && limit >= 0) => result.ok` |
| PY04-D10 | P1x | `ttl_seconds > 0 => result.ok` |
| RS01-D07 | P1x | `queued == 0 => result` |
| RS01-D12 | P1x | `cents > 0 => result.ok` |
| RS02-D05 | P1x | `(current + delta <= 2147483647 && current + delta >= (0 - 2147483648)) => result.ok` |
| RS03-D04 | P1x | `(v * factor <= 2147483647 && v * factor >= (0 - 2147483648)) => result.ok` |
| SOL01-D02 | P1x | `allowed >= amount => result.ok` |
| SOL01-D03 | P3 | `total_shares > 0 => result == total_assets * E18 / total_shares` |
| SOL01-D05 | ACT | `((is_owner && who == 0) => result == current) && ((is_owner && who != 0) => result == who)` |
| SOL01-D06 | ACT | `(sender_is_owner && bps <= max_fee) => result == bps` |
| SOL01-D07, SOL03-D08 | P3 | `result.ok => result.owed == 0` |
| SOL01-D08 | P1x | `(shares <= cap && pos_shares + shares <= cap) => result.ok` |
| SOL02-D06 | ACT | `((is_highest == false && amount > 0) => result) && ((is_highest == false && amount <= 0) => result == false)` |
| SOL02-D07 | ACT | `((sender_is_deployer && initialized == false) => result) && ((sender_is_deployer && initialized) => result == false)` |
| SOL02-D08 | P1x | `(duration > 0 && duration <= max_duration) => result.ok` |
| SOL02-D11 | P3 | `(has_previous && same_bidder) => (result.bid_of == new_bid && result.pending == prev_pending + prev_bid_of)` |
| SOL03-D01 | P3 | `supply > 0 => result == stored + dt * rate * E18 / supply` |
| SOL03-D02 | P1x / P3 | `rpt >= paid => result.ok` / `result.ok => result.value == rewards + bal * (rpt - paid) / E18` |
| SOL03-D03 | ACT | `((is_owner && duration > 0) => result) && ((is_owner && duration <= 0) => result == false)` |
| TS01-D12 | P3 | `(((page - 1) * size < n && page * size > n) => result == n - (page - 1) * size) && (((page - 1) * size >= n) => result == 0)` |
| TS02-D05 | P3 | `(now - created_at) < 86400 => result == clicks` |
| TS03-D03 | P3 | `net > 0 => result == tax * 100 / net` |
| TS03-D09 | P3 | `result.ok => result.value == amount - amount * percent / 100` |
| GO01-D07, GO02-D03, PY01-D10, PY02-D04, PY02-D08, PY04-D10, RS01-D04, RS01-D05, RS02-D01, RS02-D05, RS03-D02, RS03-D03, RS03-D04, SOL01-D02, SOL01-D08, SOL02-D08, SOL03-D02, TS01-D07, TS02-D11, TS03-D04, TS03-D09 | PAY | `NZ` |
