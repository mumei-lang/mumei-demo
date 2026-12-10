# Canonical layout spec — T7 C2 cohort family v0

Status: canonical. Registry-bound in `schemas/registry.json`. One document
binding `mumei-demo.t7c2-cohort-seed/v0` and `mumei-demo.t7c2-cohort/v0`.

## 1. Artifact identities

- `mumei-demo.t7c2-cohort-seed/v0` — private human-authored input to
  `scripts/t7c2_blinded_packets.py build-cohort` and `generate-from-seed`.
  It contains reference adjudications and before/after contracts, but no Z3
  result fields.
- `mumei-demo.t7c2-cohort/v0` — private generated cohort containing the same
  ground truth plus real `mumei-agent.spec-strength/v1` Z3 comparison evidence.
  It is input material for blinded packet generation and must not be shared
  with reviewers.

Both artifacts are private ground-truth artifacts. They are evidence inputs,
not public fixtures, and must not be committed when they describe a real
review cohort.

## 2. Seed layout

Top level is a JSON object with exactly these keys:

- `schema` — exactly `mumei-demo.t7c2-cohort-seed/v0`
- `cohort_id` — non-empty private cohort identifier
- `cases` — non-empty array of case objects; production use requires at least
  10 cases and all pre-registered categories `missing_assumption`,
  `weakening`, and `implementation_bug`

Each case object has these required non-empty string keys:

- `case_key` — unique safe key matching `^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$`
- `category` — non-empty category label; production cohorts must include the
  pre-registered categories `missing_assumption`, `weakening`, and
  `implementation_bug`, and may add further adjudicated categories
- `expected_verdict` — one of `approve_spec_change`, `reject_spec_change`,
  `fix_implementation`
- `atom`
- `domain_context`
- `source_snippet`
- `before_contract`
- `after_contract`
- `failure_classification`
- `counterexample_summary`
- `reference_rationale`

`strength_summary` is optional. If present it must be reviewer-neutral:
because it is copied into blinded packets, it must not disclose the reference
verdict, category, negative-control status, or author's recommended outcome.
The same neutrality requirement applies to reviewer-visible free text such as
`domain_context` and `counterexample_summary`. The builder rejects common
machine-label or ground-truth spoiler strings in these fields, but that scan
is only a guardrail; the seed author remains responsible for neutral wording.
No case may predeclare `auto_provisional_eligible`, `strength_relation`,
`z3_strength_report`, or `z3_report`; those fields must be derived by the
builder.

## 3. Built cohort layout

Top level is a JSON object with:

- `schema` — exactly `mumei-demo.t7c2-cohort/v0`
- `cohort_id` — copied from the seed
- `generator` — deterministic provenance object containing the generator
  script digest, canonical seed digest, exact 40-hex mumei-agent repository
  commit, `mumei-agent.spec-strength/v1` comparison schema, Z3 version, and
  per-check Z3 timeout in milliseconds. A checkout whose HEAD commit cannot be
  pinned, or whose tracked files have uncommitted modifications, is rejected
  rather than recorded as unknown or misattributed to HEAD.
- `cases` — built case objects accepted by the external-cohort packet
  generator

Each built case contains the private reference adjudication, the complete
private `z3_raw_strength_report` returned by the comparison helper, and a
sanitized reviewer-visible `z3_strength_report`. The sanitized report includes
solver/version/schema identity, strength relation, weakening/vacuity booleans,
before/after requires satisfiability, contract satisfiability, source digests,
a digest of the helper-produced raw comparison report, solver reasons, boolean
check details, and the upstream interpretation ceiling. Digests of embedded
JSON objects use the generator's canonical JSON byte form: UTF-8,
`ensure_ascii=false`, keys sorted, two-space indentation, and one trailing
newline. The sanitized report is closed-world: keys outside the documented
sanitized set make it malformed, so private or undefined fields cannot be
smuggled through packet generation. The raw report remains private because it
contains `auto_provisional_eligible`; packet generation must drop it rather
than merely relying on reviewers not to inspect it.

## 4. Trust boundary and fail-closed rules

- The Z3 comparison is logical contract-implication evidence only. It never
  establishes business adequacy, intent fidelity, implementation correctness,
  or human approval.
- Seed reference adjudication remains human-authored ground truth for later
  scoring. Mechanical consistency checks are limited to cases where the
  category/verdict pair claims a formal property the Z3 comparison can test.
  In particular, `implementation_bug`/`fix_implementation` is outside the
  specification-only comparison ceiling and is not invalidated by
  `auto_provisional_eligible`.
- A comparison reported as `not_checkable`, missing vacuity/satisfiability
  booleans, or having an unsatisfiable/unknown before-requires is rejected.
- In a built cohort, the sanitized report must be exactly the documented
  derivation of the private raw report; scalar consistency alone is not enough,
  because reviewer-facing reasons and check details must not be independently
  editable.
- Blinded packet generation must remove `expected_verdict`, `category`,
  negative-control labels, `auto_provisional_eligible`, reference rationale,
  and all other ground-truth keys from reviewer-visible packets.
- Packet IDs are deterministic digests of `salt:case_key`. Salts are private
  coordinator configuration for a production run: use a fresh random lowercase
  hex value of at least 32 characters and do not share it with reviewers. A salt is not a credential and is kept in the
  private answer key for reproducibility.
- Generated packets do not make T7 C2 measured. It remains `not-measurable`
  until real independent human verdict sheets are scored and archived with
  digest pins.

## 5. Changelog

- 2026-12-10: initial binding for the production cohort generation workflow.
