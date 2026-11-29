# Ownership-safe equivalence probes for `Str`

Date: 2026-11-30. Baseline: main `5267deb` (#407). Verifier: Mumei `0.7.1`, develop `f3f4721`.

## Root cause

The #395 mutation-equivalence probe compared scalar results inside a synthetic boolean body: `({original}) == ({mutated})`. For PY01-D08, `subcategory(label: Str) -> Str` has a pure expression body that returns the owned `label` in one branch and a `substr` result in the other. The first `if` consumes `label` on its else branch; evaluating the second body comparison then conflicts at the merge point. Mumei reports `conflicting ownership of label: ... consumed on another at merge point`. The probe is inconclusive, so the mutants at offsets 98 and 121 remained survived.

The post-#405 survivor analysis attributed these misses to `substr` clamping. That was incorrect: the equivalence probe failed before it could establish anything about `substr`.

## Fix and soundness

For a `Str`-returning atom whose original body has no top-level statements (`split_statements(original) is None`), the probe now returns `Str`, retains the original `requires`, puts `result == ({original})` in `ensures`, and runs the mutated expression as its body. The original expression is therefore spec-level rather than a second body-level ownership move.

A proof establishes that the mutated body's result equals the original expression over the whole `requires` domain. Any non-proven probe still falls through to the normal mutation kill check. Other return types, and statement-bodied `Str` atoms, retain their previous probe form.

## Conservation against main

The regenerated lane used the same develop verifier (`f3f4721`) and mutation generator as #405. Compared with main at `5267deb`, all 345 mutation identities and all case hashes are unchanged, and the killed set is identical.

| Measure | Main | With ownership-safe `Str` probe |
|---|---:|---:|
| Total mutants | 345 | 345 |
| Killed | 164 | 164 |
| Survived | 153 | 151 |
| Proven equivalent | 28 | 30 |
| Invalid / inconclusive | 0 / 0 | 0 / 0 |
| Scored denominator | 317 | 315 |
| Score | 164/317 = 51.7% | 164/315 = 52.1% |

The only outcome changes are PY01-D08 arithmetic mutants at @98 and @121 (`-` → `+`), each changing from survived to equivalent. No killed mutant or other outcome changed.

## Related output-equivalence limitation

`tests/test_output_equivalence.py` still pins the PY01-D08 output-compare oracle as inconclusive with the same ownership-checker diagnostic. That oracle is out of scope for this fix and remains unchanged.
