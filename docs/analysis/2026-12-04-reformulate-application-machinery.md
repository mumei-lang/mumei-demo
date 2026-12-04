# reformulate decision application machinery — command v2 (slice 2)

## Scope

`mumei-demo.human-decision-command/v2` + `reformulate` only. v0/v1 command
shapes, narrow_domain semantics, and all R2 evidence are byte-compatible.
No real migration lane is touched: machinery runs on copied lanes only.

## Why v2 instead of extending v1

v1 is exact-keys + `domain_restriction` mandatory + decision exactly
`narrow_domain`. Attaching reformulate to v1 would break that schema's
meaning retroactively. v2 is a new schema: v0 keys + `revised_clauses`,
decision exactly `reformulate`. Schema/decision mismatches fail closed in
both directions.

## Design decisions and their rationale

- `revised_clauses`: list of `{atom, clause_type, clause_text}` — exact
  human-typed replacement content. Non-empty list, exact keys, non-empty
  strings, no duplicate (atom, clause_type) targets. Anything else fails
  closed. The machinery never interprets, completes, or fabricates content.
- clause_type restricted to `{requires, ensures}` — the .mm spec clause
  surface. `body` is implementation content, not a specification clause:
  rewriting it would conflate specification reformulation with code
  generation, so it is schema-rejected with the reason stated. Unknown
  clause types fail closed.
- `clause_text` must not contain `;` (the clause terminator — structural
  corruption), `body:` or `\natom ` (structure injection). These are
  mechanical shape checks, not adequacy judgments.
- Replacement is exact mechanical splicing: the region between the clause
  label and its terminating `;` is replaced with the human-typed text.
  Text outside replaced regions is byte-unchanged by construction, with a
  per-step splice boundary verification that fails closed.
- NO strengthening guarantee: unlike narrow_domain, replacement may weaken
  the spec. Nothing is hidden — every replacement is disclosed as an exact
  before/after diff (`clause_diffs` with `before_exact`/`after_exact`) in
  the application artifact. The decision remains a business/domain record;
  correctness/adequacy/approval/semantic equivalence are never claimed.
- Atomic cross-file application: all replacements across all target files
  are computed before any write. Any failure — missing atom, ambiguous
  atom, unlocatable clause — writes nothing. Partial reformulation would
  hide exactly the incoherence the disclosure exists for.
- Pass gate: row transitions to formalized only when every edited spec file
  re-verifies with verifier status success (`revalidation.status` measured,
  per-file all success). Unparseable output, verifier failure, timeout, or
  any non-success status leaves the row open — fail closed.
- decision-shaped provenance never enters requirements/readiness inputs:
  reformulated rows carry no `decision_provenance` key. The laundering
  guard is unchanged.
- Real lane byte invariant: the runner digest-pins the real lane before and
  after; any byte change fails closed.

## Deliberate behavior change vs slice 1 (disclosed)

A v0 command with decision `reformulate` previously ingested and recorded
`not_established` (clause re-derivation required, never fabricated). v0
cannot carry `revised_clauses` (exact keys), so a reformulate decision
without exact human-typed content is meaningless under machinery that now
exists — record validation fails it closed with an explicit problem. v0
accept/reject/defer and v1 narrow_domain behavior is unchanged. The R2
evidence chain is untouched.

## What this evidence is not

Reformulation application evidence — even with a real qualifying external
event — is a business/domain decision record only. It is never approval,
correctness, production or business adequacy, or semantic-equivalence
evidence. The disclosed diff makes weakening visible; it does not judge it.

## Revalidation output shape — consumer compatibility

Single-file revalidation keeps the exact pre-existing top-level shape:
`spec_sha256` (sha of the verified copied spec bytes after any edit) and
`spec_unchanged` (byte comparison against the real lane). mumei-audit-consumer
-pilot#115 re-computes these exact fields as a digest-binding contract, so
dropping them would silently break independent consumer re-verification of
narrow/reformulate application artifacts. `per_file` is additive. Multi-file
reformulation intentionally omits the top-level single-file fields — a single
sha cannot represent multiple edited files honestly, and a fabricated
aggregate would be worse than absence; consumers read `per_file` there.
Regression tests pin the consumer contract for accept, narrow
strengthened/confirmatory, and reformulate paths in both rehearsal and
real-event application. An independent-review defect note: the first version
of this slice restructured revalidation around `per_file` only, which broke
the contract — caught before merge, fixed, and pinned by the regression tests.

## Exactness of the human-typed bytes

`clause_text` with leading/trailing whitespace fails closed at schema
validation: the replacement must be exactly the human-typed bytes as they
appear in the digest-bound command. The machinery never normalizes, strips,
or re-formats — whitespace is not semantics, but it IS part of the exactness
contract, and inventing a normalization rule the consumer would have to
replicate silently is worse than rejection. The applied region content is
`" " + clause_text` verbatim (one structural space after the clause label),
disclosed exactly in `clause_diffs[].after_exact`.
