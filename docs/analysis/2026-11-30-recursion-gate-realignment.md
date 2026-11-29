# Consumer realignment measurement: structural recursion admission (#1547)

Date: 2026-11-30
Author: Devin (session 67c9bf0447a14b27a52b99bdfe91e02e), at the request of the roadmap parent session

## Scope

Upstream mumei develop merged `253fd9ee` (#1547: fail closed on all
non-constructive recursion; admit structural ADT descent) after the
self-call circular-reasoning gate measured in
[2026-11-30-selfcall-gate-realignment.md](2026-11-30-selfcall-gate-realignment.md).
This record re-measures the consumer surfaces at the new head, same procedure:
build the develop release binary, run the machine-TV stability harness,
refresh specimen audits, compare outcomes excluding provenance metadata.
mumei-agent unchanged at `f6beadee`.

Verdict up front: **no outcome impact anywhere measurable; no pin or artifact
refresh is required** — same as the #1543/#1545 measurement.

## Machine-TV stability lane (71 cases, exact-tuple pins)

`check_machine_tv_stability.py` against a release binary built from mumei
`253fd9ee`:

- `failures: []` — every per-case outcome tuple matches the committed pins
  exactly, including the array-admission cases
- `outcome_transitions: {}` — base and repeat runs identical
- fixed-variant aggregate unchanged: accepted 56, source-recheck refuted 11,
  machine-outside-profile 1, inconclusive 3
- false acceptances: 0 in both passes

## Specimen audit lane (16 specimens, 171 defects)

Full refresh compared against committed artifacts:

- every outcome byte-identical once the `meta` block is excluded — detection,
  fixed false alarms (zero across the corpus), coverage verdicts; corpus
  totals unchanged (37/171 detected)
- `check_specimens.py` passes (16 specimens, 171 defects)
- the only diffs are provenance metadata (`mumei_commit` moving to
  `253fd9ee`, timestamps, and the path-dependent solidity certificate hashes
  tracked as mumei-agent#1445), so no artifact refresh is committed

## Structural explanation

#1547 changes verification semantics only for recursive definitions:
non-constructive recursion now fails closed, and structural descent on ADT
substructures is admitted. Neither the machine-TV corpus nor the specimen
corpus contains genuine recursion, so no consumer-visible outcome can move —
verified empirically rather than assumed.

## Pilot repository

Unchanged structural position: the pilot pins the released mumei v0.7.1
installer and is unreachable by develop drift.
