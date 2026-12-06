# Canonical layout spec — `mumei-demo.ymd2ord-vacuity-witnesses/v0`

Status: canonical.

## 1. Artifact identity

Vacuity witness matrix for the ymd2ord golden-path contract atoms, written as
`scenarios/real_migration_ymd2ord/vacuity_witnesses.json` and pinned into the
evidence pack as `vacuity_witnesses` (finite_observation producer class).

## 2. Layout

- `schema` — exactly `mumei-demo.ymd2ord-vacuity-witnesses/v0`
- `candidate` — host candidate identifier
- `method` — verbatim method note: exhibited witnesses are complete
  satisfiability proofs for requires clauses as written; finite non-vacuity
  indication only
- `atoms` — exactly the three contract atoms (`is_leap_year`,
  `days_before_month`, `ymd2ord_epoch_day`); each row carries
  `requires_witness` (concrete assignment), `requires_satisfied` (must be
  true), `body_evaluation` (mirror-computed body result for the witness),
  `ensures_distinguishing_power` (verbatim tie to rejecting mutation controls)
- `witness_cross_check` — linkage note to pinned host observations
- `evidence_boundary` — must disclaim host semantic-equivalence proof verbatim

## 3. Binding and versioning notes

Witness satisfaction and body evaluations are re-evaluated consumer-side
through an independent mirror implementation (`verify_ymd2ord_evidence.py`);
producer-side validation lives in `check_ymd2ord_golden_path.py`. Finite
evidence only — never whole-domain proof, correctness, adequacy, approval, or
semantic-equivalence evidence.

## 4. Changelog

- v0 (2026-12-06): initial — golden-path slice closure (certificate + vacuity).
