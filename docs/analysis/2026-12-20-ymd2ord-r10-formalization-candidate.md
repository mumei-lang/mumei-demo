# ymd2ord R10 bool-boundary formalization candidate evidence

Date: 2026-12-20

## Scope

This note records the evidence-chain shape for the **unapplied** R10
formalization candidate in `scenarios/real_migration_ymd2ord/r10_formalization_candidate.json`.
The candidate formalizes the chosen Python-input boundary inside the bounded
Mumei model: a tagged bool input interprets `False` as `0` and `True` as `1`,
then the converted year/month/day integers must satisfy the same valid-date
and range constraints before `ordinal.ymd2ord_epoch_day` is applied.

The live `requirements.json` and `agent_traceability.json` rows are intentionally
unchanged: R10/REQ-R10 remains `unformalized` and live `linked_clauses` remains
empty. Row promotion is reserved for a separate decision-application PR.

## Scoped packet-linkage deviation

As with R7, the consumed R10 packet schema has no `linked_clauses` member and
the historical consumed packet bytes are immutable. The exact future linkage is
therefore carried in digest-bound `proposed_traceability_row.linked_clauses`.
This is a transparent scoped deviation, not a silent packet rewrite and not a
claim that the historical packet itself contained clause links.

## Contract and validation chain

`r10_candidate/bool_boundary.mm` contains three atoms. The candidate-only
location is deliberate: until a separate application PR promotes the row, these
bytes are not part of the live `mumei/` input surface and must not perturb
decision-application revalidation:

1. `bool_to_i64` — primitive `False -> 0` / `True -> 1` conversion;
2. `int_like_to_i64` — tagged bounded-model input conversion;
3. `ymd2ord_int_like_epoch_day` — application of the existing calendar/range
   constraints to converted values and application of the ordinal dependency.

The generated certificate is recheckable with `mumei verify-cert` against the
pinned boundary and ordinal dependency bytes. The validation artifact
`spec_validation_r10_bool_boundary_candidate.json` is deliberately **not** a
`*_reqlinked.json` live supplementary shard because there is no live linkage
yet. It uses only the candidate-scoped proposed REQ-R10 row as traceability
input. It independently reports `valid` clause informativeness, disconnected
clauses, duplicate clauses, postcondition vacuity, and precondition
satisfiability for all three atoms, with REQ-R10 roll-up `valid` for the
proposed row only.

The one-way digest binding is intentional: the candidate pins the validation
artifact digest, while the validation artifact pins the derived
proposed-traceability input digest rather than candidate bytes. This avoids a
circular byte binding while still letting consumers recompute both sides.

## Vacuity boundary

A bool-valued year converts only to `0` or `1`, so it cannot satisfy the normal
`year >= 1970` domain in this bounded model. That arithmetic consequence is
disclosed in the candidate metadata but is **not** treated as a separate
vacuous proof artifact. Positive non-vacuity evidence comes from solver
precondition-satisfiability for the wrapper. Since bool-converted years cannot
satisfy the year domain, that non-emptiness cannot rest on bool year inputs
alone; valid tagged integer inputs exist in the bounded model.

`is_bool`, `int_value`, and `bool_value` are tagged input representations in
the bounded Mumei model. They do not prove Python host type dispatch, arbitrary
host type behavior, or host-runtime semantic equivalence. Finite observations
and hash equality support auditing but are never sufficient formalization
evidence by themselves. The candidate does not claim implementation approval,
production acceptance, business adequacy, or host Python type-dispatch
equivalence.

## Raw artifact digest pins

Every digest below is the SHA-256 of the exact raw bytes at the stated path.
Consumers should recompute rather than trust this table.

| artifact | sha256 |
|---|---|
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm` | `c80302160d3c3e346814cdd62ddac06a76ed4531350edca335b5887a69f1e317` |
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json` | `c1ba58df0f621d2b09571266db3e9262cf157e3d90ea7062e596d07f0bcd3dd0` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm` | `3eacff20a763722ec7fc06732f00e25b910b66c344a68582d6197016f004677a` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json` | `e191726ad442e1f20644c3e11d773650e04fc6225cbd48bd19b50195eb69ebdf` |
| `scenarios/real_migration_ymd2ord/r10_formalization_candidate.json` | `fee2694c1bf93f650de968d4826ea3fbf2ebf49b3aceb28513254d8b68834b4e` |
| `scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json` | `1ee4e0a452abca951fdb17017b03e52ff7b77c0bc04bacd278ac34c2e16d6c95` |
| `proofs/human-decision-application/ymd2ord-r10-decided/decision-packet.consumed.json` | `1afedf740a260665bd7f6430df83de3ad64a5dce9e201ca1b64c8091ac196252` |
| `proofs/human-decision-application/ymd2ord-r10-decided/application.json` | `d8440c6548dd983b92c3ad980d437fedb1fe2f02e8d2dd6904799029433fe013` |
| `scenarios/real_migration_ymd2ord/requirements.json` | `e10ffcc84a32cbe96f7fd477569920812aeb4fedacffbea3f807175cb2acffdf` |
| `scenarios/real_migration_ymd2ord/agent_traceability.json` | `98507d7f3dad6064c93e1be32e7c0647bd49de8c43a4b12d246bbc5580899b3d` |

## Consumer recheck

```bash
python3 scripts/check_ymd2ord_r10_formalization_candidate.py
python3 scripts/generate_reqlinked_validation.py --check
python3 scripts/verify_ymd2ord_evidence.py
python3 -m pytest tests/test_ymd2ord_r10_formalization_candidate.py -q
```
