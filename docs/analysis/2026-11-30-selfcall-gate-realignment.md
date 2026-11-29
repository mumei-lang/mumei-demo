# Consumer realignment measurement: upstream self-call circular-reasoning gate

Date: 2026-11-29/30
Author: Devin (session 67c9bf0447a14b27a52b99bdfe91e02e), at the request of the roadmap parent session

## Scope

Upstream mumei develop merged two verification-behavior changes after the
array-admission commit `7011dbdc`:

- `12978037` — fail closed on recursive call cycles missing `decreases`
  measures (#1543, circular-reasoning gate)
- `48e85f8e` — add a decreases measure to verified_merge_sort (#1545)
- (plus `2c3cf3d7`, a structural-recursion design document, #1546)

This record measures whether the consumer surfaces in this repository change
outcome at the new upstream head `2c3cf3d7` (mumei-agent unchanged at
`f6beadee`). Verdict up front: **no outcome impact anywhere measurable; no pin
or artifact refresh is required.**

## Machine-TV stability lane (71 cases, exact-tuple pins)

`check_machine_tv_stability.py` was run against a release binary built from
mumei `2c3cf3d7` (the same harness CI runs, both repeat passes):

- `failures: []` — every per-case outcome tuple matches the committed pins
  exactly, including the three array-admission cases pinned in #381
  (`GO01-D04`, `PY01-D08`, `PY02-D04` accepted)
- `outcome_transitions: {}` — base and repeat runs identical
- fixed-variant aggregate unchanged: accepted 56, source-recheck refuted 11,
  machine-outside-profile 1, inconclusive 3
- false acceptances: 0 in both passes

Conclusion: the circular-reasoning gate does not alter any machine-TV outcome.
Expected structurally — the 71-case corpus is straight-line foreign-code
translation without recursive call cycles — but now verified empirically.
**The stability pins need no update.**

## Specimen audit lane (16 specimens, 171 defects)

A full specimen audit refresh was run with mumei-agent `f6beadee` and the
mumei `2c3cf3d7` binary, then compared against the committed artifacts:

- **Every outcome is byte-identical**: per-specimen detection counts, fixed
  false alarms (0 across the corpus, as established in #381), coverage
  verdicts — comparing refreshed `coverage.json` files against the committed
  ones with only the `meta` block excluded yields zero differences, and
  `check_specimens.py` passes (16 specimens, 171 defects).
- The only diffs are provenance metadata: `mumei_commit` moving from
  `9a1ab6b4` to `2c3cf3d7` and regeneration timestamps. Since the outcomes
  are identical, the committed artifacts remain accurate evidence and no
  artifact refresh is committed; embedding new timestamps and hash churn
  without any outcome change would be noise, not evidence.

### Secondary observation: solidity proof-certificate hash nondeterminism

In `sol-01`/`sol-02` audit artifacts, the `content_hash`/`proof_hash` values
of `z3_check_result: unknown` guard-trace entries (requires/ensures both
trivially `true`) differ across runs **even at an unchanged toolchain**: two
consecutive same-binary refreshes produced different hashes. These certificate
hashes are therefore not reproducible run-to-run (plausibly the hashed content
covers a generation timestamp). This is orthogonal to the self-call gate, and
no consumer depends on those values today, but it is worth upstream attention
if proof-certificate hashes are ever meant to be independently recheckable —
a certificate whose content hash is not reproducible cannot be re-verified
byte-for-byte by a consumer.

## Pilot repository (mumei-audit-consumer-pilot)

Structurally unaffected: the pilot pins the released mumei **v0.7.1**
installer (`install.sh --version v0.7.1`) rather than moving develop, and its
audit action pin `f6beadee` is unchanged. No upstream develop change can reach
the pilot surface until a mumei release or an action-pin update, so there is
nothing to realign.

## Conclusion

Upstream #1543/#1545 changes verification behavior only for recursive call
cycles, and neither the machine-TV corpus nor the specimen corpus contains
genuine recursion. Measured impact is zero on every consumer surface:

| surface | measurement | result |
| --- | --- | --- |
| machine-TV 71-case pins | exact-tuple harness, new binary | zero failures, zero transitions |
| specimen detection | full refresh vs committed artifacts | byte-identical outcomes (37/171 corpus detection unchanged) |
| fixed-specimen alarms | full refresh | still zero across all 16 specimens |
| pilot repo | structural analysis | pinned v0.7.1 release; unreachable by develop drift |

Further upstream change is possible (c5db is confirming circularity handling
in legacy unsupported paths); the same measurement procedure applies — build
the new develop binary, run the stability harness, refresh specimens, compare
outcomes excluding provenance metadata.
