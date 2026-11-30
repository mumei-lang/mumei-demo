# TS02-D05 accepted transition realignment (mumei#1591, exact Int re-encoding fallback)

Measured 2026-11-30 against mumei develop `fdc1f35f` (post-#1591 exact Int re-encoding fallback after all BV tiers unknown).

## Verdict transition: exactly one, as predicted

Full `run_machine_tv_bench.py` run (71 cases × buggy/fixed) against the pre-update pins shows **exactly one verdict difference**:

- **TS02-D05 fixed: `inconclusive` → `accepted`** — the exact Int re-encoding fallback resolves the last bitvector-tier unknown for this case. GO02-D01 remains the sole `inconclusive` case (genuine equivalence hardness, correctly classified).
- **Kill-rate safety condition holds**: all 71 buggy outcomes unchanged (69 `source_refuted`, 2 `source_outside_profile`, 0 `accepted`) — no previously distinguished case became conflated.

Pins updated: TS02-D05 fixed → `["proven", "accepted"]`; aggregate fixed_native accepted 57→58, inconclusive 2→1.

## Cost

Full bench wall clock on this 2-core VM: **165.6 s** (vs 164.1 s in the same-day pre-#1591 measurement — noise-band identical). The recheck cost composition changes: TS02-D05 no longer burns machine-TV recheck budget on an unresolvable equivalence, so future runs shift ~40 s of recheck time off the matrix, though the single-run wall difference is within measurement noise (±4% same-binary band) because z3/build stages dominate the critical path.

## Notes

- No consumer vocabulary change: the outcome string `accepted` is already in the pins lexicon.
- TS02-D05's transition closes the anticipated pre-publish re-check item in the v0.7.2 release notes: the verdict-transition section now needs updating to include TS02-D05 accepted before publication.
