# Decision-to-refinement rehearsal loop — design and boundaries (mumei-demo#556)

## What this is

The mechanical loop that *would* consume a real externally inspectable human
decision into specification refinement, re-validation, and regenerated
readiness evidence — proven end-to-end on a COPY of the easter3 lane with an
explicitly synthetic agent-authored decision for R2.

Pipeline: decision-record validation → refinement application to the copied
requirements → cross-row impact enumeration → re-validation of the copied
spec with the real verifier → regenerated readiness diff → byte-stable
rehearsal artifacts under `proofs/decision-rehearsal/easter3-r2/`.

## What this is not — the authority boundary

- the rehearsal decision is synthetic and agent-authored. **Commit authorship
  is not human review** in this repository's agent-driven workflow, and
  nothing in the rehearsal artifacts is approval, correctness, adequacy, or
  semantic-equivalence evidence;
- the real easter3/ymd2ord/payment-ledger lanes are byte-untouched — the
  runner verifies lane digests before and after and fails closed if anything
  changes. R2 remains `needs_review` in the real lane;
- the rehearsal runner accepts ONLY `agent-authored-rehearsal` authority.
  It rejects even well-formed `human-external` records: ingestion machinery
  for real decisions does not exist yet by design. Closing any real row
  requires a separate concrete human decision event.

## How a real human decision will be ingested later

The machinery does not change — only the authority path does:

1. a human decision happens externally (e.g. a GitHub PR review or issue
   comment) and is recorded in a decision record with `human-external`
   authority: provenance kind, concrete github.com URL, actor login, and
   exact content binding (decision text + sha256);
2. validation checks the provenance shape — actorless, self-referential,
   malformed, or content-unbound claims fail closed today;
3. a future ingestion runner (NOT built here) would additionally verify the
   external event itself — fetching the referenced comment/review and
   checking the content binding against it — before the record may touch a
   real lane. Shape-validity alone is never sufficient, and this slice
   deliberately does not build that path.

## Weakening discipline

`narrow_domain` and `reformulate` decisions require clause re-derivation.
The rehearsal records that as required work instead of fabricating clause
text — no specification is ever weakened merely to make verification pass,
and no clause content is invented by the machinery.

## Evidence

- `proofs/decision-rehearsal/easter3-r2/rehearsal.json` — byte-stable
  rehearsal artifact (regeneration-verified in tests). Byte-stability holds
  for regeneration in the same environment with the same verifier binary and
  inputs — it is a determinism property of the loop, not a cross-environment
  reproducibility guarantee
- real lane untouched: open rows before `["R2"]`, rehearsal-copy after `[]`,
  real-lane R2 status unchanged
