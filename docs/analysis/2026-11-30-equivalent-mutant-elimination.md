# Equivalent-mutant machine elimination: methodology and first measurement

2026-11-30. Implements the lever identified in [2026-11-30-mutation-batch2-inventory.md](2026-11-30-mutation-batch2-inventory.md): machine-checked elimination of equivalent mutants from the mutation-control scored pool.

## Methodology

A mutant is semantically equivalent when original and mutated bodies agree on the whole `requires` domain — no contract can ever kill such a mutant, so counting it as a survivor inflates the survivor pool without carrying information about contract strength. The harness now builds a synthetic probe atom per mutant:

```
atom mutant_equivalence_probe(<same params>) -> bool
    requires: <same requires clause>;
    ensures: result == true;
    body: { (<original body>) == (<mutated body>) }
```

verified by mumei itself with the same binary. **Exclusion is proof-only and conservative**: anything short of a proof — refuted, inconclusive, solver timeout, unsupported struct equality, unparseable signature — falls through to the normal kill check, so exclusion can never hide a killable mutant. This is the honest exclusion criterion the task required: the benchmark is not distorted because equivalence is machine-proven per mutant, not pattern-guessed. Circularity note: the probe relies on the verifier under test, but only in the safe direction — a verifier too weak to prove equivalence simply keeps the mutant in the pool.

## First measurement (mumei develop binary)

| | before | after |
|---|---:|---:|
| mutants | 341 | 341 |
| killed | 156 | 156 |
| survived | 185 | 168 |
| proven-equivalent | — | 17 |
| score | 45.7% | **48.1%** |

- **Killed count exactly unchanged (156)** and 168 + 17 = 185: every excluded mutant came out of the survivor pool, validating that proof-only exclusion removes noise and nothing else.
- Distribution: GO02-D01 13 (the clamp-boundary family predicted in the batch-2 inventory), TS02-D05 3, RS01-D02 1. By operator: constant 10, relational 4, arithmetic 3.
- GO02-D01's honest survivor count drops 15 → 2 (the two arithmetic sign flips, which are genuine requirement-ceiling survivors).

## Cost

Worst case doubles verifier calls (probe + kill check for unproven probes). The full regeneration completed in minutes at `--jobs 8`; the measured wall time is recorded in `proofs/MUTATION.md` like every run.

## Honest limitations

- Struct-returning bodies (several rust/go cases) do not yield provable probes today — verifier input limitations — so their mutants stay in the pool. The 17 are a lower bound on corpus equivalence.
- Proven-equivalence is exact for the requires domain as written in the contract; it does not model machine-level definedness differences the spec language cannot express.
