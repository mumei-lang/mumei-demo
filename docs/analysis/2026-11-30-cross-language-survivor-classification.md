# Cross-language mutation survivor classification (go / rust / solidity / typescript)

Date: 2026-11-30. Base: `main` at `3d01a50`. Verifier: Mumei 0.7.1 (`ac90609`). Inputs: the committed
`proofs/mutation.json` (341 mutants, 156 killed, 185 survived) produced by PR #379.

This completes the per-case classification that `2026-11-29-mutation-score-analysis.md` and
`2026-11-30-mutation-contract-strengthening.md` did for Python only. Nothing in `proofs/` or any contract
changed in this PR; this document is analysis only.

## 1. Method

Every surviving mutant (all languages, 185) was re-checked mechanically, then the non-Python survivors (127)
were judged by hand against the case's `contract.json` requirement and its `ensures`.

1. **Mechanical equivalence oracle.** For each survivor the mutated fixed body was compared against the fixed
   port with the existing `port_fidelity.output_equivalence(case, body, …, variant="fixed")` (the same
   solver output-compare oracle the fidelity gate uses). `matched` means Z3 proved the mutant returns exactly
   the fixed port's output on every input admitted by `requires`: a **true equivalent mutant** that no
   contract can kill. `diverged` means a separating input exists; `inconclusive` means the oracle could not
   decide (opaque helper calls, `abstraction_boundary_only` payload differences, loops).
2. **Hand classification** of everything not `matched`:
   - **A — requirement-strength ceiling.** The mutant changes behaviour that the stated requirement does not
     pin: guard tightening/loosening that stays inside a one-directional property, success-path arithmetic the
     requirement does not mention, or the branch of a different actor (owner/deployer path).
   - **A-payload** — a sub-bucket of A: the mutant only changes the `value`/`start` payload of an
     `ok: false` rejection (`0` → `1`). The native code has no such payload (it raises/returns an error), so the
     difference is an artefact of the port's `Parsed { ok, value }` encoding. The oracle reports most of these
     as `abstraction_boundary_only`.
   - **B — genuine contract gap.** The requirement text explicitly states the behaviour the mutant breaks, but
     the `ensures` does not encode it.
   - **C — true equivalent** (`matched` from step 1).

## 2. Results

| language | survivors | A | A-payload | B | C (matched) |
|---|---:|---:|---:|---:|---:|
| go | 34 | 16 | 2 | 1 | 15 |
| rust | 39 | 27 | 7 | 1 | 4 |
| solidity | 32 | 26 | 5 | 1 | 0 |
| typescript | 22 | 11 | 4 | 1 | 6 |
| **total (non-Python)** | **127** | **80** | **18** | **4** | **25** |

Oracle outcomes for the 127: 25 `matched`, 77 `diverged`, 25 `inconclusive`.

Per case (cases with at least one survivor):

| case | function | killed/total | survivors | A | A-payload | B | C(matched) |
|---|---|---:|---:|---:|---:|---:|---:|
| GO01-D02 | `restockHandler` | 4/9 | 5 | 5 | 0 | 0 | 0 |
| GO01-D03 | `releaseHandler` | 0/5 | 5 | 5 | 0 | 0 | 0 |
| GO01-D07 | `reportHandler` | 0/5 | 5 | 2 | 1 | 1 | 1 |
| GO02-D01 | `percentileAt` | 11/26 | 15 | 2 | 0 | 0 | 13 |
| GO02-D03 | `formatSummary` | 0/4 | 4 | 2 | 1 | 0 | 1 |
| RS01-D02 | `remaining_daily_allowance` | 1/3 | 2 | 0 | 0 | 1 | 1 |
| RS01-D03 | `request_transfer` | 1/9 | 8 | 7 | 0 | 0 | 1 |
| RS01-D04 | `split_payment` | 2/3 | 1 | 0 | 1 | 0 | 0 |
| RS01-D05 | `account_at` | 1/2 | 1 | 0 | 1 | 0 | 0 |
| RS01-D06 | `request_transfer` | 0/9 | 9 | 8 | 0 | 0 | 1 |
| RS01-D07 | `close_account` | 1/2 | 1 | 1 | 0 | 0 | 0 |
| RS01-D12 | `charge_fee` | 2/3 | 1 | 1 | 0 | 0 | 0 |
| RS02-D01 | `read_request` | 1/5 | 4 | 2 | 1 | 0 | 1 |
| RS02-D05 | `incr` | 6/11 | 5 | 4 | 1 | 0 | 0 |
| RS03-D02 | `mean` | 2/3 | 1 | 0 | 1 | 0 | 0 |
| RS03-D03 | `invert2x2` | 4/5 | 1 | 0 | 1 | 0 | 0 |
| RS03-D04 | `scale` | 3/8 | 5 | 4 | 1 | 0 | 0 |
| SOL01-D02 | `transferFrom` | 1/3 | 2 | 1 | 1 | 0 | 0 |
| SOL01-D03 | `sharePrice` | 3/4 | 1 | 1 | 0 | 0 | 0 |
| SOL01-D05 | `setFeeRecipient` | 1/3 | 2 | 2 | 0 | 0 | 0 |
| SOL01-D06 | `setWithdrawFeeBps` | 1/2 | 1 | 1 | 0 | 0 | 0 |
| SOL01-D07 | `_payFee` | 2/4 | 2 | 2 | 0 | 0 | 0 |
| SOL01-D08 | `deposit` | 2/6 | 4 | 2 | 2 | 0 | 0 |
| SOL02-D06 | `cancelBid` | 0/2 | 2 | 2 | 0 | 0 | 0 |
| SOL02-D07 | `init` | 1/2 | 1 | 1 | 0 | 0 | 0 |
| SOL02-D08 | `init` | 2/6 | 4 | 3 | 1 | 0 | 0 |
| SOL02-D11 | `bid` | 1/3 | 2 | 1 | 0 | 1 | 0 |
| SOL03-D01 | `rewardPerToken` | 3/7 | 4 | 4 | 0 | 0 | 0 |
| SOL03-D02 | `earned` | 1/5 | 4 | 3 | 1 | 0 | 0 |
| SOL03-D03 | `notifyRewardAmount` | 1/3 | 2 | 2 | 0 | 0 | 0 |
| SOL03-D08 | `getReward` | 0/1 | 1 | 1 | 0 | 0 | 0 |
| TS01-D07 | `parsePriority` | 3/8 | 5 | 3 | 1 | 1 | 0 |
| TS01-D12 | `paginate` | 3/6 | 3 | 1 | 0 | 0 | 2 |
| TS02-D05 | `clicksPerDay` | 3/7 | 4 | 1 | 0 | 0 | 3 |
| TS02-D11 | `linkStats` | 0/1 | 1 | 0 | 1 | 0 | 0 |
| TS03-D03 | `effectiveTaxRate` | 3/4 | 1 | 1 | 0 | 0 | 0 |
| TS03-D04 | `parseItem` | 1/3 | 2 | 1 | 1 | 0 | 0 |
| TS03-D05 | `pageFooters` | 4/5 | 1 | 0 | 0 | 0 | 1 |
| TS03-D09 | `applyDiscount` | 3/8 | 5 | 4 | 1 | 0 | 0 |

### 2.1 Category B — genuine contract gaps (4)

| case | requirement clause not encoded | surviving mutant | clause that would kill it |
|---|---|---|---|
| RS01-D02 `remaining_daily_allowance` | "… and 0 once spending passes the limit" | `{ 0 }` → `{ 1 }` in the over-limit branch (oracle: diverged) | `spent_cents > limit_cents => result == 0` |
| TS01-D07 `parsePriority` | "a missing priority defaults to 3" | `value: 3` → `4` (oracle: diverged) | `missing => (result.ok && result.value == 3)` |
| SOL02-D11 `bid` | "their funds are owed through pending returns" | outbid branch `prev_pending + prev_bid_of` → `-` (oracle: diverged) | `(has_previous && same_bidder == false) => result.pending == prev_pending + prev_bid_of` |
| GO01-D07 `reportHandler` | "a large one is capped" | `has_limit && limit < 0` → `has_limit \|\| limit < 0`: every explicit limit is rejected instead of capped (oracle: inconclusive, opaque `slice_to` call; divergence judged by hand, e.g. `has_limit = true, limit = n + 1`) | `(has_limit && limit > n) => (result.ok && result.value == n)` |

All four are the same shape as PY01-D08: the requirement sentence has a second clause that the one-property
`ensures` leaves out. None has been strengthened here. Each one changes the case hash, so it needs the full
re-certification chain from PR #379 (4 contract-bench arms including 3 LLM arms × 3 runs, fidelity rescore,
mutation, native replay, regression, adversarial and output-equivalence reports). It should also pass the new
native boundary replay guard (`scripts/run_boundary_replay.py`, companion PR) at the new clause's boundary before it is adopted.

Not counted as B:

- SOL02-D11 same-bidder branch (`pending: prev_pending + prev_bid_of` → `-` when `same_bidder`): the
  requirement only covers the outbid bidder, so this is A.
- GO01-D07 / GO02-D03 `limit < 0` → `limit <= 0` / `< 1`: the requirement says a negative limit is rejected, not
  that zero is accepted, so this is A.

### 2.2 Category C — true equivalent mutants (25)

All 25 are oracle-`matched`. They are concentrated in clamp code that `requires` makes unreachable, or where
both branches agree at the boundary:

- **GO02-D01 `percentileAt` (13 of 15 survivors).** `requires: pct <= 100` makes the upper clamp
  `(n * pct + 99) / 100 - 1 > n - 1` unreachable, so every mutant of that branch is equivalent. Most guard
  constants are also equivalent under integer division. The remaining 2 (`+ 99` → `- 99` in the lower guard,
  `- 1` → `+ 1` in the upper guard) are oracle-inconclusive because of the opaque `pick` call. They are A: they
  can change which sample is read, and the requirement does not pin that.
- **`<` ↔ `<=` at a clamp where both branches agree at equality:** GO01-D07, GO02-D03, TS01-D12 (×2),
  TS03-D05.
- **`>` → `>=` where both branches agree at equality:** RS01-D02, RS01-D03, RS01-D06.
- **RS02-D01 `pick(words, 0)` → `pick(words, 1)`:** the `method` binding is unused.
- **TS02-D05 `clicksPerDay` (3):** day-bucket clamp constants are equivalent under integer division.

C mutants are correct survivors. They stay in the denominator and cap the achievable score below 100% even
with perfect contracts: removing all 27 proven-equivalent mutants (25 here plus 2 Python) gives 156/314 = 49.7% overall.

### 2.3 Category A — design ceiling (98, including 18 payload)

The dominant shapes are:

- **Guard tightening inside a one-directional property** (`<= 0` → `<= 1`, `<` → `<=` on the reject guard,
  overflow-guard `>` → `>=`). Examples: GO01-D02/D03, RS01-D03, RS02-D05, RS03-D04, SOL02-D08, TS03-D04,
  TS03-D09.
- **Success-path arithmetic the requirement does not mention.** Examples: RS01-D03/D06 `spent ± amount` and
  the transfer-like families (the Rust analogue of PY03-D01/D06), GO01-D03 `stock ± qty`, SOL03-D01/D02
  reward arithmetic, SOL01-D03 share price, TS03-D03 tax-rate scaling.
- **Another actor's branch** (owner/deployer/non-highest-bidder path) in access-control requirements:
  SOL01-D05/D06, SOL02-D06/D07, SOL03-D03.
- **A-payload (18):** rejection payload constants, every one `ok: false, value: 0` → `1`.

## 3. Cross-check with the Python classification

The same oracle on the 58 Python survivors gives 2 `matched` (PY03-D05 `offset > n` → `>=`, and PY02-D08 `hours * 60` → `61` in the reject guard, where `hours * 61 + minutes <= 0` and `hours * 60 + minutes <= 0` coincide for non-negative inputs),
8 `inconclusive` and 48 `diverged`.

The earlier hand estimate of Python C was "~4-6". Only 2 are proven equivalent mechanically. PY02-D05
`daily[i] > threshold` → `>=` is equivalent by hand, but the oracle reports it as inconclusive because the body
has a loop. So Python C should be read as **2 proven + 1 hand-argued**, not 4-6.

## 4. Limitations

- **The B/A boundary is a reading of the requirement sentence.** A different reading of "capped" (GO01-D07)
  or "owed through pending returns" (SOL02-D11) could move a mutant between A and B.
- **`inconclusive` mutants were classified by hand and are not solver evidence.** 25 non-Python survivors
  fall in this group.
- **The oracle compares a mutant with the fixed port, not with native code.** A `matched` mutant is
  equivalent to the model. If the model itself abstracts native behaviour (as PY01-D08 did for n ≥ 3), the
  mutant could still differ natively.
- **The per-mutant snapshot is not committed.** It can be regenerated with the script in Appendix A.

## Appendix A — reproducing the oracle step

Each survivor's mutated body is rebuilt from the committed fixed port with `run_mutation_control.apply`, which
uses the `at`/`from`/`to` recorded in `proofs/mutation.json`. It is then compared with
`port_fidelity.output_equivalence(..., variant="fixed")` under that function's default policy: a solver output
compare, with finite-input comparison for loop bodies. Run it from the repository root on `main` at `3d01a50`:

```python
import json, os, sys
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, 'scripts')
import run_mutation_control as mc
import port_fidelity as pf
M = os.environ['MUMEI_BIN']  # trusted absolute path
d = json.load(open('proofs/mutation.json'))
cases = {c['id']: c for c in mc.cb.load_cases()[0]}
jobs = []
for c in d['cases']:
    for k, m in enumerate(c['mutants']):
        if m['outcome'] != 'killed':
            jobs.append((c['id'], k, m))
def run(job):
    cid, k, m = job
    case = cases[cid]
    _, body = mc.split_fixed(case)
    cand = pf.body_inner(mc.apply(body, m))
    try:
        r = pf.output_equivalence(case, cand, M, 120, variant='fixed')
    except Exception as e:
        r = {'outcome': 'error', 'reason': str(e)[:200]}
    return {'case': cid, 'idx': k, 'from': m['from'], 'to': m['to'], 'at': m['at'],
            'context': mc.context(body, m, 40), 'outcome': r.get('outcome'), 'reason': r.get('reason'),
            'method': r.get('method')}
with ThreadPoolExecutor(8) as p:
    rows = list(p.map(run, jobs))
json.dump(rows, open('equiv_survivors.json', 'w'), indent=1)
from collections import Counter
print(Counter((r['case'][:2], r['outcome']) for r in rows))
```

Counting policy:

- `matched` → C.
- Every other outcome (`diverged`, `inconclusive`, `error`) was classified by hand into A, A-payload or B, using
  the rules in §1.
- A-payload is the mechanical subset of A: `from == "0"`, with an `ok: false, <field>: 1` rejection in the
  mutated context.
- The four B cases are the hand judgments listed in §2.1. Every non-`matched` survivor that is not one of
  those four is A.
