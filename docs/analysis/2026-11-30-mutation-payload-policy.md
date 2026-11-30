# Mutation policy: no mutants on `ok: false` payload literals

Date: 2026-11-30. Base: `main` after #419. Verifier: mumei `0.7.1`, develop `f3f4721`.

The [lever sizing](2026-11-30-p2-p3-lever-sizing.md) found 25 survivors that were `constant 0→1` mutants of a payload field inside an `ok: false` struct literal, such as `Parsed { ok: false, value: 0 }`. The native functions raise or return an error and have no payload, so these mutants test the port's `Parsed { ok, value }` encoding, not the specimen. The parent chose to stop generating them, rather than adding contract clauses that would pin the encoding.

## Change

`mutants()` in `scripts/run_mutation_control.py` skips `constant` mutants whose token lies in a field value of a struct literal that also contains `ok: false`. Everything else is still mutated:
- guard constants;
- constants inside `ok: true` literals (for example SOL01-D07's `owed`);
- non-constant operators.

## Conservation

The mutants were keyed by case, operator, `from`/`to` and context:
- 345 mutants became 320. Exactly 25 were removed and none were added.
- All 25 removed mutants had previously **survived**. No killed or equivalent mutant was removed.
- No remaining mutant changed outcome.

## Score

| Snapshot | Killed | Survived | Equivalent | Total | Score |
|---|---:|---:|---:|---:|---:|
| Before (#410) | 177 | 138 | 30 | 345 | 177/315 = 56.2% |
| After | 177 | 113 | 30 | 320 | **177/290 = 61.0%** |

| Language | Before | After |
|---|---:|---:|
| Go | 68.9% | 72.1% |
| Python | 38.4% | 41.8% |
| Rust | 46.7% | 52.8% |
| Solidity | 43.6% | 48.0% |
| TypeScript | 88.4% | 93.8% |

No contract, port, `case_hash` or LLM result changed.

Of the 113 remaining survivors:
- the levers measured in the sizing doc reach 108: P2 48, P1x 32, P3 20 and ACT 8;
- 5 remain at the requirement ceiling.
