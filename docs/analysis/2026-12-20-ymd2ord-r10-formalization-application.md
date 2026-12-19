# ymd2ord R10 bool-boundary formalization application

Date: 2026-12-20

## Result

The previously merged, historically unapplied R10 bool-boundary formalization
candidate is now applied to the live `R10` / `REQ-R10` rows as a disclosed
decision application. The live row state is `formalized`, and the live
`linked_clauses` are exactly equal as parsed JSON to the candidate's
digest-bound `proposed_traceability_row.linked_clauses` (JSON object key order
is not semantic).

The consumed human-decision packet schema has no `linked_clauses` member and
those historical bytes are immutable. This application therefore uses the
same scoped deviation as the R7 lane: exact linkage is carried by the
digest-bound candidate proposed row, while the application artifact records
strict before/after byte copies and consumer recheck methods.

The two immutable R7-era validation artifacts pin the exact traceability
bytes they measured, but their `inputs.traceability.path` is only the logical
input name. The application evidence therefore carries a machine-readable
`historical_traceability_input_binding`: the pinned digest resolves to
`proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json`,
which is byte-identical to the R10 before-state and connected to the live head
by the R10 after-state. Strict consumers reject path-only interpretation,
current-live-byte interpretation, missing byte-state evidence, digest mismatch,
and continuity mismatch instead of choosing an ambiguous reading.

## Validation performed

- `python3 scripts/check_ymd2ord_r10_formalization_candidate.py --mumei-bin /home/ubuntu/repos/mumei/target/debug/mumei`
  passed with certificate recheck.
- `python3 scripts/check_ymd2ord_r10_formalization_application.py --mumei-bin /home/ubuntu/repos/mumei/target/debug/mumei`
  passed with certificate recheck.
- `python3 scripts/verify_ymd2ord_evidence.py --json` reports `ok: true`;
  the decision-application chain-extension edge and the R10 formalization
  application validation edge are both `established`.
- Focused negative regressions cover missing historical byte-state binding,
  path-only/live-byte interpretation, byte-state digest/content divergence,
  continuity digest escape, and live rollback; each fails closed.

These checks establish read-only internal evidence-chain consistency for the
pinned bytes. They are not approval, correctness, production acceptance,
host-language equivalence, host Python type-dispatch equivalence, extraction
fidelity, or business adequacy. Finite observations and digest equality are
never sufficient formalization evidence by themselves.

## Raw artifact digest pins

Consumers can recompute every sha256 below from the committed bytes without
producer cooperation.

| artifact | sha256 |
|---|---|
| `proofs/human-decision-application/ymd2ord-r10-formalization/application.json` | `54f036721c21435e2e25ca325e5ff0bad5ed208e188c4c8d6849e3d39eac4218` |
| `proofs/human-decision-application/ymd2ord-r10-formalization/requirements.before.json` | `e10ffcc84a32cbe96f7fd477569920812aeb4fedacffbea3f807175cb2acffdf` |
| `proofs/human-decision-application/ymd2ord-r10-formalization/requirements.after.json` | `459d78cc1914098545bd6fded902411093003ceb70b0235e82e163ee8707e80b` |
| `proofs/human-decision-application/ymd2ord-r10-formalization/traceability.before.json` | `98507d7f3dad6064c93e1be32e7c0647bd49de8c43a4b12d246bbc5580899b3d` |
| `proofs/human-decision-application/ymd2ord-r10-formalization/traceability.after.json` | `65cf8921b437f7362b07ca9181276df80b6362a1ac5c0abcc5de60e190068dfa` |
| `proofs/human-decision-application/ymd2ord-r7-formalization/traceability.after.json` | `98507d7f3dad6064c93e1be32e7c0647bd49de8c43a4b12d246bbc5580899b3d` |
| `scenarios/real_migration_ymd2ord/spec_validation_after_epoch_refinement_reqlinked.json` | `bdcc8c6692227096a8cb38c82c51577a4c40350f32fe4c4d6ad8062849b30c8f` |
| `scenarios/real_migration_ymd2ord/spec_validation_r7_adjacent_reqlinked.json` | `1be5dc6225af39b669ad49ecc04d4c977fafb74783bca13d7df2f6b52e98ef1f` |
| `scenarios/real_migration_ymd2ord/r10_formalization_candidate.json` | `fee2694c1bf93f650de968d4826ea3fbf2ebf49b3aceb28513254d8b68834b4e` |
| `scenarios/real_migration_ymd2ord/spec_validation_r10_bool_boundary_candidate.json` | `1ee4e0a452abca951fdb17017b03e52ff7b77c0bc04bacd278ac34c2e16d6c95` |
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.mm` | `c80302160d3c3e346814cdd62ddac06a76ed4531350edca335b5887a69f1e317` |
| `scenarios/real_migration_ymd2ord/r10_candidate/bool_boundary.proof.json` | `c1ba58df0f621d2b09571266db3e9262cf157e3d90ea7062e596d07f0bcd3dd0` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.mm` | `3eacff20a763722ec7fc06732f00e25b910b66c344a68582d6197016f004677a` |
| `scenarios/real_migration_ymd2ord/mumei/ymd2ord.proof.json` | `e191726ad442e1f20644c3e11d773650e04fc6225cbd48bd19b50195eb69ebdf` |
| `scenarios/real_migration_ymd2ord/requirements.json` | `459d78cc1914098545bd6fded902411093003ceb70b0235e82e163ee8707e80b` |
| `scenarios/real_migration_ymd2ord/agent_traceability.json` | `65cf8921b437f7362b07ca9181276df80b6362a1ac5c0abcc5de60e190068dfa` |
