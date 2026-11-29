# Mutation contract strengthening batch: PY01-D08 re-certification

Follow-up to [2026-11-29-mutation-score-analysis.md](2026-11-29-mutation-score-analysis.md). That report recommended strengthening the PY01-D08 contract, which it had verified experimentally, and doing it as one re-certification batch. This batch applies a corrected version of that strengthening and re-certifies every artifact keyed by the case hash. It also checks whether the transfer family (PY03-D01/D02/D06) can be strengthened without leaving its literal requirement.

Branch base: `5bb1c35` (origin/main). Verifiers used: the contract-bench verifier recorded in `proofs/results/*.json`, `mumei 0.6.23` at `663efd3`, plus a Lean dual check at mumei-lean `5005d36`. Mutation control and the fidelity rescore used `mumei 0.7.1` at `ac90609`.

## 1. What changed

| Case | Before | After |
|---|---|---|
| PY01-D08 `subcategory` (buggy.mm and fixed.mm share the header) | `ensures: n == 1 => result == label;` | `ensures: (n == 1 => result == label) && (n == 2 => result == parts[1]);` |

No other contract, port body or `contract.json` changed, and nothing under `specimens/` changed. The case hash moved from `8441cc2` to `ea02297`.

### 1.1 Why `n == 2` and not the pre-verified `n >= 2`

The 2026-11-29 experiment used `(n >= 2 => result == parts[1])`. It killed both survivors and kept the fixed proof and the buggy refutation. This batch first re-certified exactly that clause. That round of evidence showed that the clause misstates the requirement whenever n >= 3:

- The requirement says the result is "the part after the first ':'". `contract.json` models the label as the list of its `:`-separated parts.
- For `"p1:p2:p3"` (parts = `[p1, p2, p3]`, n = 3), native replay of the fixed Python returned `subcategory('p1:p2:p3') -> 'p2:p3'`. That is the rest of the string, not `parts[1]`.
- So the `n >= 2` clause asserts something the fixed implementation does not do when n >= 3. It was still provable because the fixed port body uses the same `parts[1]` abstraction, so proof and port agreed with each other while both disagreed with native behaviour.
- The LLM-only arm found this first. It rejected the fixed version in **3/3** runs with the witness `parts=[1,2,3], n=3, label=1 ("1:2:3")`. LLM-only false positives rose from 5 to 6.
- Native replay classified that witness as *not reproduced*, because native returns `'p2:p3'` and does not violate the requirement. The replay therefore pointed at a gap between the contract model and native behaviour, not at a defect in fixed.

The adopted clause `n == 2 => result == parts[1]` holds exactly where the model coincides with native behaviour (one `:`). It says nothing about n >= 3, where the result is a concatenation the i64 model cannot express. Checks with the same verifiers:

| Check | `n >= 2` (round 1, discarded) | `n == 2` (adopted) |
|---|---|---|
| fixed reference port | proven | proven (Z3 `unsat`, Lean dual check verified) |
| buggy reference port | refuted (out-of-bounds `parts[1]` at n = 1) | refuted (same) |
| survivor `if n >= 2` → `if n > 2` | killed | killed |
| survivor `if n >= 2` → `if n >= 3` | killed | killed |
| agrees with native at n >= 3 | **no** (`'p2:p3'` ≠ `parts[1]`) | yes (unconstrained) |

Lesson: a strengthening that kills mutants and keeps proof and refutation intact still needs checking against native behaviour across the whole `requires` domain. The mutation control and the reference proof share the port's own abstraction, so neither of them can catch this kind of modelling distortion.

### 1.2 Transfer family (PY03-D01 / D02 / D06): not strengthened

Each requirement states a one-directional property and says nothing about the success-path arithmetic as an equality:

| Case | Requirement | Ensures (unchanged) | Killed / survived |
|---|---|---|---:|
| PY03-D01 | A transfer only succeeds for a positive amount. | `result.ok => amount > 0` | 1 / 11 |
| PY03-D02 | A successful transfer never leaves the sender with a negative balance, fee included. | `result.ok => result.src >= 0` | 2 / 10 |
| PY03-D06 | A transfer that fails changes no balance. | `result.ok == false => (result.src == src && result.dst == dst && result.house == house)` | 0 / 12 |

All three share one 12-mutant fixed body. The surviving mutants fall into three groups:

- **Guard tightening:** `amount <= 0` → `<= 1`, `src >= amount + 25` → `>`, `25` → `26` in the guard. These only reject more transfers. Under `ok => P` or `!ok => Q`, a mutant that fails more often can never violate the property.
- **Guard loosening outside the requirement:** `<=` → `<` kills only D01, `amount + 25` → `amount - 25` kills only D02, and the `||` → `&&` on the destination/open check survives everywhere. None of the three requirements says that a transfer to a missing or closed account must fail.
- **Success-path arithmetic:** `src - amount - 25` sign/constant changes, `dst + amount`, `house + 25`. D02 kills only the mutant that can push the sender below zero (`25` → `26` in the debit). The others make the sender richer or change `dst`/`house`, and no requirement mentions those amounts.

Adding a guard or a full arithmetic equality to any of these ensures would give one contract two requirements, which breaks the benchmark's one-contract/one-requirement design. The batch leaves them unchanged and adds a test that pins the three ensures texts (see §4).

PY02-D05 (sum equality over an array fold) stays skipped. The current spec language cannot express it.

## 2. Measured mutation score

Full mutation rerun with `mumei 0.7.1` at `ac90609` (341 mutants, 71 baseline ports proven), followed by a PY01-D08 `--only` rerun after the `n == 2` correction:

| | Before (origin/main) | After | Δ |
|---|---:|---:|---:|
| **all** | 154 / 341 (45.2%) | 156 / 341 (45.7%) | +2 |
| python | 27 / 87 (31.0%) | 29 / 87 (33.3%) | +2 |
| go | 26 / 60 (43.3%) | 26 / 60 (43.3%) | 0 |
| rust | 25 / 64 (39.1%) | 25 / 64 (39.1%) | 0 |
| typescript | 53 / 75 (70.7%) | 53 / 75 (70.7%) | 0 |
| solidity | 23 / 55 (41.8%) | 23 / 55 (41.8%) | 0 |
| relational | 37 / 94 | 38 / 94 | +1 |
| constant | 62 / 153 | 63 / 153 | +1 |

Exactly two mutant outcomes changed, both in PY01-D08:

- relational `>=` → `>` at 21 (`if n > 2 { parts[1] } else { label }`): survived → killed
- constant `2` → `3` at 24 (`if n >= 3 { parts[1] } else { label }`): survived → killed

The third PY01-D08 mutant was already killed and still is. The full rerun under 0.7.1 reproduced every other mutant outcome, so the verifier upgrade (0.6.23 → 0.7.1) introduced no drift. That matches §1 of the 2026-11-29 report.

## 3. Re-certified / regenerated evidence

| Artifact | How | Result |
|---|---|---|
| `proofs/results/mumei.json` + `PY01-D08/fixed.proof.json` | `run_contract_bench.py --arm mumei --only PY01-D08 --lean-bridge` (recorded verifier `663efd3`) | buggy refuted, fixed proven, certificate re-recorded (Z3 `unsat`, Lean dual check verified), vacuity `ok` |
| `proofs/results/llm-*.json`, `mumei-llm-*.json`, `llm-contract-*.json` + `PY01-D08/mumei-llm/*-run{1,2,3}.fixed.proof.json` | `--arm llm --arm mumei-llm --arm llm-contract --runs 3 --only PY01-D08` | 3 runs × 3 arms re-recorded (per-arm outcomes below) |
| mumei-llm fidelity gate metadata | `--fidelity-rescore` with `0.7.1` at `ac90609` | 238 rows rescored, 0 reused; 201 accepted / 37 blocked; no gate decision changed |
| `proofs/RESULTS.md`, README contract-bench block | `run_contract_bench.py --render-only`, `--check` | 71 cases, 0 problems |
| `proofs/mutation.json`, `proofs/MUTATION.md` | full `run_mutation_control.py` rerun + `--only PY01-D08`, `--render-only`, `--check` | 71 cases, 0 problems |
| `proofs/native_replay.json`, `proofs/REPLAY.md` | full `run_native_replay.py` (no `--only` support), `--check` | 71 references agree; 227 witnesses (was 226); 426 ports |
| `proofs/REGRESSION.md` | `run_regression_gate.py`, `--check` | up to date |
| `proofs/OUTPUT_EQUIVALENCE_COVERAGE.md` | `report_output_equivalence_coverage.py`, `--check` | regenerated, up to date |
| `proofs/adversarial/` | `check_adversarial_port_corpus.py --check` | 25 / 25 pass |
| `scripts/machine_tv_stability_pins.json` | `check_machine_tv_stability.py` with `0.7.1` (pins not edited) | 71 / 71 pins match; PY01-D08 buggy `refuted/source_refuted`, fixed `proven/machine_outside_profile` |

PY01-D08 per arm (3 runs each):

| Arm | buggy | fixed |
|---|---|---|
| mumei (reference ports) | refuted | proven |
| LLM only | violated 3/3 | holds 2/3, **violated 1/3** (run 3, witness `parts=[1,2,3], n=3`) |
| mumei + LLM port | refuted 3/3 | proven 3/3, fidelity gate accepted 3/3 |
| mumei + LLM contract | refuted 3/3 | proven 3/3, vacuity `ok` 3/3 |

All three LLM-written contracts constrained both branches, using `n > 1` rather than `n == 2` for the second one, so they make the same n >= 3 modelling claim as the discarded round-1 clause.

Report deltas vs origin/main that follow from the PY01-D08 re-run:

- `RESULTS.md`: LLM-only fixed proven `66 (66–67)` → `66 (65–67)`, false positive `5 (4–5)` → `5 (4–6)`, python both-right 14/15 → 13/15.
- `REGRESSION.md`: LLM review flaky cases 6 → 7, with PY01-D08 added.
- `REPLAY.md`: fixed witnesses not reproduced 2 → 3, with PY01-D08 n = 3 added.

These are the LLM-only arm's single run-3 rejection. It is the same n >= 3 reading, which the fixed native implementation does not violate.

Incidental regeneration effects:

- The full native-replay and mutation reruns record per-call timing and budget fields that the committed artifacts predate. This accounts for most of the JSON diff; verdicts and classifications outside PY01-D08 are unchanged.
- `proofs/mutation.json` records `baseline_check` evidence per case.
- `tests/test_run_port_divergence.py` needed no net change. Round 1 temporarily had one extra raw-proven LLM buggy port, and the final data restores 26 rows / 12 cases.

LLM provenance: the arms ran against model `gpt-6-luna` through a local forwarding proxy. The proxy rewrote only the request model id, so rows keep their recorded label `openai/gpt-6-luna`. The provider accepted the bare id and rejected the prefixed one. The client compatibility fallback dropped `temperature` and `max_tokens` on retry, so these re-runs are not temperature-pinned. Cost and model-time figures for the re-run rows are newly measured.

## 4. Tests

The new tests in `tests/test_run_mutation_control.py` run in CI via `.github/workflows/specimens.yml`:

- `test_committed_py01_d08_mutants_are_all_killed`
- `test_py01_d08_ensures_constrains_both_n_branches`: pins the exact `n == 2` clause.
- `test_py03_contracts_remain_single_property` (3 cases): pins the one-requirement scope of the transfer contracts.

## 5. Remaining python survivors (58)

Classified with the 2026-11-29 scheme:

| Category | Count | Cases |
|---|---:|---|
| A — requirement-strength ceiling (by design) | ~50 | PY03-D01/D02/D06 transfer (33, §1.2), PY02-D08 (11), PY03-D05 (6), PY04-D10 (2), PY01-D10, PY02-D04, PY03-D03 and part of PY02-D05 |
| B — genuine contract gap | 1 | PY02-D05 `let extra = 0` → `1`: needs sum equality over an array fold, which the spec language cannot express |
| C — true equivalent mutants | ~4-6 | for example PY02-D05 `daily[i] > threshold` → `>=` |

Category B shrank from 2-4 to 1: both PY01-D08 survivors are gone. The A/C split of the rest is unchanged from the 2026-11-29 report.

## 6. Limitations and open items

- The PY01-D08 model is still a list-of-parts abstraction. For n >= 3 the contract deliberately says nothing, because the real result (`'p2:p3'`) is not representable. A string-level model would be needed to pin it.
- The 2026-11-29 experiment, and this batch's first round, would have shipped a contract that is wrong for n >= 3. It was caught only because the LLM-only arm and native replay disagree with the contract model. The mutation control has no access to native behaviour. A cheap guard for future strengthening batches: before committing a strengthened ensures, replay native behaviour on inputs at the boundary of each new clause.
- The contract-bench rows keep the historical `0.6.23` verifier identity. Mutation and the fidelity rescore now run on `0.7.1`. Moving contract-bench to `0.7.1` would be a full 71-case re-certification of every arm.
- go/rust/solidity survivors are still not classified per case.
