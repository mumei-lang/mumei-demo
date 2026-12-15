# W1-5: re-verifying tracked `.mm` files with the W1-1/W1-2 Core

Every tracked `.mm` file in mumei-demo (`6cb6af9f`, 269 files) and mumei-agent
(`9c2ea3fe`, 20 files) was verified with two Core builds:

- old: mumei `2a50eeab` (v0.7.5, before #1777)
- new: mumei `93d74f63` (develop after #1777 and #1781)

Each file ran as `mumei verify --json <path>` from the checkout root, with
`LD_LIBRARY_PATH=/opt/z3-4.14.1/lib`. All 578 runs reported `z3_version`
`4.14.1.0`. Apart from phase timings, stderr was identical between the two
Cores for every file.

## Result

| Repository | old → new exit code | Files |
| --- | --- | ---: |
| mumei-demo | 0 → 0 | 174 |
| mumei-demo | 1 → 1 | 89 |
| mumei-demo | 4 → 4 | 3 |
| mumei-demo | 0 → 3 | 3 |
| mumei-agent | 0 → 0 | 5 |
| mumei-agent | 1 → 1 | 15 |

Outside the 3 changed files, the JSON outputs were identical apart from timing
fields. The three exit-4 files are the
`tests/fixtures/contract-bench-prereg-corpus/` placeholders, which are not Mumei
source and fail to parse under both Cores.

No file hit the #1777 trap, where a `//` comment swallows a clause's `;`. A
grep for clause lines whose `//` comes before the terminating `;` also found
nothing.

## Changed files: a skipped `requires` reported as `success`

`evidence/machine-tv/pilot_add.mm`, `pilot_max.mm` and `pilot_mul.mm` spelled
their precondition `requires: x >= 0 and y >= 0;`. Mumei does not parse `and`,
so the clause was dropped with `Skipped unsupported Z3 clause: requires clause
'x >= 0 and y >= 0': unexpected trailing input starting at token
Ident("and")`. The old Core still reported `success`; the new Core reports
`unverifiable` (exit 3) with one `skipped_clause_details` entry.

Inside the atom, the skip only weakened the assumptions: each body proves its
postcondition on every input. The precondition was never checked as a contract,
though, and a call site failed with `callee precondition ... is not a closed
expression` instead of a real precondition check. Under the new Core the
generator (`scripts/generate_machine_tv_instruction_stream_pilot.py`) can no
longer build these sources at all, because `mumei build` verifies first.

The fix writes the intended conjunction as `x >= 0 && y >= 0`. The contract is
not weakened, and the new Core verifies all three with `skipped_clauses: 0` and
the ensures `proved`. The pilot objects regenerated with the new Core from the
fixed sources are byte-identical to the committed ones (`f76c3bc3…`,
`7f1f5136…`, `fbd51483…`), and so are the objects the old Core builds from the
original sources. The instruction-stream artifacts and content-addressed
objects therefore need no change.

`tests/test_machine_tv_pilot_sources.py` covers this in the release-binary lane
of `integration.yml`:

- every pilot clause avoids word operators and inline comments and ends in `;`
- each pilot verifies with no skipped clause
- the old `and` spelling is `unverifiable`
- an unguarded caller fails with `precondition_violated`, and a guarded caller
  verifies
- a wrong postcondition is rejected

Run against the old Core, the `and`-spelling tests fail (exit 0 instead of 3).

## Raw artifact digest pins

| Artifact | SHA-256 | Bytes |
| --- | --- | ---: |
| [`evidence/2026-12-16-w1-5-mm-reverification.json`](evidence/2026-12-16-w1-5-mm-reverification.json) | `d3ce938fcdf5979cf768852993311894bde95f39510486524deff7cb68d2286e` | 143046 |

The artifact has one row per file with the exit code, status, `skipped_clauses`
and `skipped_clause_details` count under each Core. It records the runs before
this fix.
