# `real_migration_easter3` — second real migration golden-path slice

Second real migration candidate: the method-3 (`EASTER_WESTERN`) arithmetic core of
`dateutil.easter.easter`, pinned at `dateutil` commit `a78cbd81d5d03b5f126eb36edb92bca78972c804`,
`src/dateutil/easter.py` sha256 `45493f50cebe09265c9e9e5fc62c73b8ab44f009a644880ccbbc8a22de4d9ccb`.

## Scope

- In scope: the integer month/day computus for `year in [1583, 4099]`, method fixed to 3,
  packed as `month * 100 + day` (a documented encoding refinement).
- Out of scope, deliberately: `datetime.date` object construction, methods 1/2, the `ValueError`
  rejection path, non-integer input coercion.
- The selection analysis is `docs/analysis/2026-12-03-replacement-second-candidate.md`.

## What the evidence here is — and is not

- `requirements.json` carries the atomic decomposition R1-R12, domain decisions, finite host
  observations, and boundary categories. Finite observations are not host semantic-equivalence
  proof; the host domain is all integers, the contract domain is `[1583, 4099]`.
- `mumei/easter3.mm` is the agent-drafted non-vacuous contract: its range invariants
  (month in {3,4}, March 22-31 / April 1-25 envelope) are independent spec clauses verified
  by the toolchain, not restatements of the body arithmetic.
- `mutation_controls.json` pins finite sensitivity controls including one explicitly classified
  accepted fidelity gap (M7).
- The checker additionally performs an **exhaustive in-domain concordance sweep**: it simulates
  the contract under truncated division semantics for every year in `[1583, 4099]` and compares
  against the host reference. This is stronger than finite sampling but is still bounded-domain
  evidence, not host semantic equivalence.
- No generated weak artifact exists for this candidate: the deterministic no-LLM audit emitted
  zero migration candidates for this file (the function was not proposed for migration), which is
  itself recorded as extraction-difficulty provenance in the analysis doc.

## Running

```bash
python3 scripts/check_easter3_golden_path.py
python3 -m pytest tests/test_real_migration_easter3.py
```
