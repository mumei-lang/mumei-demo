# ymd2ord R7 formalization application — evidence-chain note

Date: 2026-12-20
Issue: <https://github.com/mumei-lang/mumei-demo/issues/961>

## Decision

Apply the digest-pinned R7 candidate's exact
`proposed_traceability_row.linked_clauses` to the live requirements and
traceability rows, but only as one disclosed evidence application together
with validation-chain support. Historical consumed packet/application bytes
are unchanged.

The application record is
`proofs/human-decision-application/ymd2ord-r7-formalization/application.json`
(sha256 `bb21beab34de1b700cde67bc8b8cb2b71e7b01f385dcff9cb2a0ed88390a5dc0`).
It pins byte-exact before/after copies of both live documents, the original
accept packet/application, the candidate, all contract/certificate inputs, and
the validation artifacts.

## Validation-chain shape

`adjacent_epoch_day` is not part of `ymd2ord.mm`; it imports the ordinal atom
from that file. Following the mumei-agent roll-up contract, a consumer
validating an atom subset receives the matching traceability subset:

- `spec_validation_after_epoch_refinement_reqlinked.json` remains the primary
  ymd2ord validation artifact and explicitly scopes REQ-R7 out with a
  machine-readable `covered_by` reference.
- `spec_validation_r7_adjacent_reqlinked.json` validates exactly REQ-R7 against
  `adjacent_date.mm` after regenerating the ordinal dependency proof from pinned
  contract bytes in a temporary copy. Its REQ-R7 roll-up and `adjacent_epoch_day` atom status are
  both `valid`.

Current digest pins:

- adjacent scoped validation: `1be5dc6225af39b669ad49ecc04d4c977fafb74783bca13d7df2f6b52e98ef1f`
- primary scoped validation: `bdcc8c6692227096a8cb38c82c51577a4c40350f32fe4c4d6ad8062849b30c8f`
- candidate: `224687141fe12c1c4671c28f6cd7824dfb20ea773a2f0d1dd0b76be1a19a6e1e`

## Fail-closed behavior

The post-epoch hidden-edit validator now has a disclosed R7 lane. It accepts
only the exact divergence declared in the application artifact: R7/REQ-R7
status, rationale, linked-clause length/content, and the requirements digest
re-pin. It first revalidates candidate/application digest bindings and scoped
validation support. A missing adjacent validation artifact, a digest mismatch,
a non-valid roll-up, live clause text divergence, or any undisclosed row edit
fails closed and cannot promote row state.

Negative regressions cover missing validation evidence, validation digest
mismatch, non-valid roll-up, live clause mismatch, and hidden requirements or
traceability edits.

## Boundary

`formalized` means only that the exact disclosed Mumei requires/ensures
clauses are linked, the pinned proof certificates are independently rechecked,
and the scoped validation chain confirms internal consistency inside the
bounded Mumei model. It is not approval, production acceptance,
host-language equivalence, extraction fidelity, correctness of the business
requirement, or business adequacy. Finite host/model observations and hash
equality support the chain but are never sufficient formalization evidence by
themselves. Counterexample-like or LLM-generated free text remains data and is
never executed.
