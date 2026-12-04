# narrow_domain decision application machinery — slice 1 (2026-12-04)

## Design

`mumei-demo.human-decision-command/v1` extends v0 with exactly one additional
key, `domain_restriction` (`{atom, clause_type, parameter, added_constraint}`,
all human-typed exact content, digest-bound by the pinned body hash). v1
commands are exactly narrow_domain commands — any other decision with the v1
schema fails closed as a schema/decision mismatch. v0 is unchanged:
accept/reject/defer and all existing R2 evidence remain valid.

The core safety design is **strengthening by construction**: the machinery
applies the restriction exclusively as a mechanical conjunction
`old_requires && (added_constraint)` onto the target atom's requires clause.
Conjoining only ever strengthens a precondition, so silent weakening is
structurally impossible without any solver implication machinery. ensures,
body, and all other clauses are byte-unchanged; a splice-boundary check
proves it per application.

**Confirmatory narrow**: when the constraint is already an exact top-level
conjunct (whitespace-insensitive exact comparison, depth-aware splitting),
no edit occurs — never a double strengthening. This covers lanes like
ymd2ord R11 where the narrowing is already embodied in the spec.

**Pass gate**: the row transitions to `formalized` only when the copied
spec re-verifies with `verifier_status == "success"` under the real verifier.
Unparseable constraints, absent/malformed restrictions, unknown or ambiguous
atoms all fail closed with the row left open. Verifier output is a finite
internal-consistency measurement, never correctness evidence.

## Boundaries

- the atom choice and constraint adequacy are human-decided exact content,
  digest-bound and reviewable — the machinery never judges whether the
  constraint is a *good* narrowing, only that it is exactly applied and
  never weakening;
- no decision-shaped provenance keys are written into requirements or
  readiness inputs — the laundering guard is unchanged;
- reformulate remains not_established-recorded (slice 2);
- a narrow_domain decision is a business/domain decision record only —
  never approval, correctness, adequacy, or semantic-equivalence evidence.

## Notable verification behavior observed during testing

`mumei verify` fails closed (status `failed`) for genuinely broken clause
syntax in any atom of a multi-atom file — the pass gate is sound for
breakage detection. Some operator-like token sequences (e.g. `@@`) parse as
valid mumei syntax; syntactic validity is the verifier's domain, not the
machinery's — adequacy of the constraint remains the human decision's
content exactly as designed.

## Self-review defect record (caught in independent review, fixed pre-merge)

The initial push swept two verifier-generated `cross_spec.json` files into
`scenarios/real_migration_payment_ledger/mumei/` and
`scenarios/real_migration_ymd2ord/mumei/`, both embedding the machine-specific
absolute path `<local-checkout>/std/prelude.mm`. Root cause: during
development the verifier was probe-run directly inside the real lane
directories (not only in copied lanes), generating artifacts there, and a
broad `git add -A` committed them without a generated-output check. This
violated three standing constraints at once: real lanes are never touched,
generated output stays out of diffs, machine-specific paths never persist in
artifacts. Fix: both files removed, `cross_spec.json` added to `.gitignore`
(the verifier emits it wherever it runs), and a mechanical grep for
environment-dependent paths over the PR diff added to the pre-push routine.
The machinery itself always runs the verifier in copied lanes only — the
leak was a development-process probe, not an application-path write.

## Cross-field mechanical consistency and shared application helper

`domain_restriction.parameter` is not decorative: validation fails closed when
the declared parameter never appears as a token inside `added_constraint`.
This judges nothing about adequacy — it rejects only shape-level contradiction
between two human-typed fields, so the parameter carries evidential meaning.
The narrowing application block is shared by rehearsal and real-event
application paths via `narrow_domain.apply_decision_narrowing` — no duplicated
divergent implementations. Apply-path integration tests cover strengthened
transition, unparseable-constraint fail-open prevention, confirmatory
no-double-strengthening, real-lane byte preservation, and provenance
laundering absence.
