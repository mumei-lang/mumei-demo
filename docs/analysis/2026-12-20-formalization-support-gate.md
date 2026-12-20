# Validation-chain-aware formalization support gate (mumei-demo#966)

Date: 2026-12-20
Status: implementation design note and evidence boundary

## Scope

This note documents the narrow hardening of copied-lane decision application
and decision rehearsal for mumei-demo#966. It is not an ingestion redesign and
not a rehearsal UX redesign.

The hardened gate has five mechanical properties:

1. a syntactically non-empty or fake `linked_clauses` row never by itself
   makes an accept transition `formalized`;
2. honest absence of formalization support still permits an unformalized
   accept after measured successful revalidation;
3. malformed, stale, unavailable, contradictory, or ambiguous support is
   invalid evidence and fails closed rather than being treated as absence;
4. copied lanes containing multiple `.mm` files never validate merely the
   first glob result — the packet must digest-bind validation evidence whose
   provenance declares exactly one live lane `.mm` input, otherwise
   revalidation is `not_established` and no decided-status transition occurs.
   The narrow implementation therefore validates the exact declared singleton
   artifact set; zero, duplicate, or multi-reference declarations are treated
   as ambiguous rather than partially validated;
5. accept/reject transitions are applied only after measured successful
   revalidation. Failed verification remains measured failure, while
   malformed, unavailable, stale, or ambiguous evidence remains
   `not_established`; those categories are not collapsed. A nonzero verifier
   process exit is measured failure even if stdout claims `success`.

## Support contract boundary

`mumei-demo.formalization-support/v0` is a producer-supplied machine-readable
manifest whose only evidentiary value is exact, consumer-recheckable binding
among already pinned artifacts. It requires exact lane/row identity, exact
proposed clauses, digest-bound candidate and `.mm` contract artifacts, a
digest-bound `mumei-agent.spec-validation/v1` artifact with target-row-only
scope and valid roll-up, exact proof-certificate artifacts, and an exact
`mumei_verify_cert` consumer-recheck certificate set. The machinery executes
that recheck in a throwaway flat artifact directory before applying a valid
formalized transition; the declaration alone is not treated as recheck
evidence. Certificates carrying trusted or otherwise unverified atoms are not
valid formalization evidence, and symlinked artifact references are lane-scope
escapes rather than in-lane pinned inputs.

The support object never executes producer text. It never establishes human
approval, implementation correctness, production acceptance, business
adequacy, host-language type-dispatch equivalence, extraction fidelity, or
semantic equivalence. Finite verifier output, hash equality, certificate
presence, or validation-artifact presence alone is not formalization evidence.
The contract only prevents unlinked fake text from masquerading as the already
disclosed validation-chain evidence needed for the narrow copied-lane
`formalized` transition.

## Copied-lane mutation boundary

Verification now runs in a throwaway measurement copy for application and
rehearsal. For application, the state copy is diffed against its input digest manifest; additions, removals,
and modifications outside the intended requirements/spec-edit surface fail
closed. This is a producer-local pipeline self-check, not independent consumer
verification. Consumers can recompute artifact digests and rerun the pipeline
from the pinned inputs.

## Raw artifact digest pins

The design and positive fixture use these raw artifact bytes. Consumers should
recompute digests from the repository bytes rather than trusting this table.

| artifact | sha256 |
|---|---|
| `scenarios/real_migration_ymd2ord/r10_formalization_candidate.json` | `fee2694c1bf93f650de968d4826ea3fbf2ebf49b3aceb28513254d8b68834b4e` |
| `scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json` | `1ee4e0a452abca951fdb17017b03e52ff7b77c0bc04bacd278ac34c2e16d6c95` |
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm` | `c80302160d3c3e346814cdd62ddac06a76ed4531350edca335b5887a69f1e317` |
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json` | `c1ba58df0f621d2b09571266db3e9262cf157e3d90ea7062e596d07f0bcd3dd0` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm` | `3eacff20a763722ec7fc06732f00e25b910b66c344a68582d6197016f004677a` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json` | `e191726ad442e1f20644c3e11d773650e04fc6225cbd48bd19b50195eb69ebdf` |
| `scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json` | `bdcc8c6692227096a8cb38c82c51577a4c40350f32fe4c4d6ad8062849b30c8f` |

## Non-goals

- no broad ingestion, retrieval, actor-policy, or rehearsal UX redesign;
- no rewriting of historical consumed packet bytes, proof verdicts, proof
  hashes, `z3_check_result`, or generated certificates;
- no incorporation of unapplied candidate `.mm` artifacts into the live input
  surface;
- no claim that rehearsal formalization is adoption, approval, production
  acceptance, or semantic-equivalence evidence.
