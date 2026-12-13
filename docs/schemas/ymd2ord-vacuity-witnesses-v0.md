# Canonical layout spec — `mumei-demo.ymd2ord-vacuity-witnesses/v0`

Status: canonical. Registry-bound in `schemas/registry.json`.

## 1. Artifact identity

Vacuity witness matrix for the ymd2ord golden-path contract atoms, written as
`scenarios/real_migration_ymd2ord/vacuity_witnesses.json` and pinned into the
evidence pack as `vacuity_witnesses`. The pack records a raw SHA-256
`content_identity` edge with producer classification `finite_observation`
and `adoption_evidence: false`; the separate witness replay is a
`finite_observation` check.

## 2. Layout of the committed artifact

- `schema` — exactly `mumei-demo.ymd2ord-vacuity-witnesses/v0`
- `candidate` — host candidate identifier
- `method` — explanatory string about requires satisfiability as written
  and the finite scope of the non-vacuity evidence
- `atoms` — one object for each of the three contract atoms, listed below
- `witness_cross_check` — explanatory string about linkage to the pinned
  host observations; the witness checks do not independently verify that note
- `evidence_boundary` — string including the literal
  `Never host semantic-equivalence proof`

Each atom object has these fields:

- `name` — contract atom identifier
- `requires_witness` — concrete argument object
- `requires_satisfied` — boolean `true` in the committed artifact
- `body_evaluation` — integer result of the fixture mirror at that assignment
- `ensures_distinguishing_power` — explanatory string tying the written
  ensures clause to the rejecting mutation controls

| Atom | Argument keys | Requires mirror | Body mirror |
| --- | --- | --- | --- |
| `is_leap_year` | `year` | Integer in 1970–9999 | Gregorian leap result as 0 or 1 |
| `days_before_month` | `month` | Integer in 1–12 | Days before that month in a non-leap year |
| `ymd2ord_epoch_day` | `year`, `month`, `day` | Integers denoting a valid Gregorian date in 1970–9999 | Days since 1970-01-01 |

## 3. Binding and versioning notes

Both `check_ymd2ord_golden_path.py::validate` and
`verify_ymd2ord_evidence.py::verify_vacuity_witnesses` recompute requires
satisfaction and body results with their respective mirrors. Both build a
dictionary keyed by atom name and check the resulting name set; a later row
with the same name replaces an earlier row. Neither enforces row order,
exact field sets or strict JSON. The mirror checks use Python `isinstance`
with `int` and ordinary value equality, not strict JSON integer typing.
These are checks on the fixture, not general shape validators for arbitrary
JSON. For example, a top-level JSON `null` skips the producer's witness
checks, and the standalone consumer witness check expects an object.

The producer checker additionally checks the schema string, the truthiness
of each surviving row's `requires_satisfied`, and the boundary substring
above; it does not require the flag to be literally boolean `true` or the
whole boundary string to match. The standalone consumer witness check does
not check these three fields. Neither witness check verifies the candidate
string or the explanatory notes. The full consumer recheck separately
checks the artifact's digest against the pack and invokes the producer
checker.

A satisfying assignment shows that the written requires clause is
satisfiable. The body evaluation and mutation-control references are finite
non-vacuity evidence only — never whole-domain proof, correctness, adequacy,
approval, adoption, or semantic-equivalence evidence.

## 4. Changelog

- v0 (2026-12-06): initial — golden-path slice closure (certificate + vacuity).
- v0 (2026-12-13): registry binding and clarification of the existing layout
  and checks; no artifact or runtime change.
