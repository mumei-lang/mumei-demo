# Real Human Decision Application: `payment_ledger` L3/L5 & `ymd2ord` R7 (`defer`)

- **Date**: 2026-12-09
- **Tracking issue**: `mumei-lang/mumei-demo#565`
- **Authorized actor**: `AkiraTamai` (validated offline against `mumei-demo.decision-actor-policy/v0`)
- **Boundary**: Each recorded `defer` is a business/domain decision record only — never approval, correctness, adequacy, or semantic-equivalence evidence. By design, a `defer` makes zero lane-byte mutations and retains each decision packet open for future decisions.

## 1. Applied Real Human Decisions (4 Rows)

| Lane | Row | Decision | Public Event | `defer.established` | Re-validation | Lane Mutation |
|---|---|---|---|---|---|---|
| `real_migration_payment_ledger` | `L3` | `defer` | `mumei-demo#808#issuecomment-7548587446` | `true` | `measured` | 0 bytes (packet retained open) |
| `real_migration_payment_ledger` | `L5` | `defer` | `mumei-demo#809#issuecomment-7548611385` | `true` | `measured` | 0 bytes (packet retained open) |
| `real_migration_ymd2ord` | `R7` | `defer` | `mumei-demo#810#issuecomment-7548625281` | `true` | `measured` | 0 bytes (packet retained open) |
| `real_migration_ymd2ord` | `R10` | `defer` | `mumei-demo#811#issuecomment-7550148296` | `true` | `measured` | 0 bytes (packet retained open) |

Note on `ymd2ord` `R10`: an initial `narrow_domain` comment (`mumei-demo#811#issuecomment-7548637713`) correctly failed closed (`narrowing.status = "not_established"`) because Python `bool` exclusion cannot be written as an `.mm` `i64` `domain_restriction`; the authorized actor subsequently posted `defer` (`mumei-demo#811#issuecomment-7550148296`), completing public structured decision coverage across all `#565` rows (with deferred rows remaining explicitly open/unformalized per `#565`).

## 2. Digest Pins

| Artifact | SHA-256 |
|---|---|
| `proofs/human-decision-application/payment-ledger-l3/application.json` | `d393f2188d21501acce2334a728d4a254a930ae11bfac09a5e9c795f6c380124` |
| `proofs/human-decision-application/payment-ledger-l3/external-event.retrieval-recorded.json` | `263214de2f8c7de01da06223ca480525a9f8b5ecff559a24234691fc2aeec347` |
| `proofs/human-decision-application/payment-ledger-l3/requirements.after.json` | `fd9b145d7099558f40f929c5731c680b49b272138e1289481c059ff1198458c9` |
| `proofs/human-decision-application/payment-ledger-l5/application.json` | `aa7dadc690ecf3da560298328f229fffd01091e2887841c262457e619c6a5328` |
| `proofs/human-decision-application/payment-ledger-l5/external-event.retrieval-recorded.json` | `1f075f462fd99cd4198b1326a67274927ad3ff6bce239f6e9ee393d2bc1e4147` |
| `proofs/human-decision-application/payment-ledger-l5/requirements.after.json` | `fd9b145d7099558f40f929c5731c680b49b272138e1289481c059ff1198458c9` |
| `proofs/human-decision-application/ymd2ord-r7/application.json` | `41794c79d49b27141f0f9f2f95ff445b85b008516e89f46ebfe7a5b51d00f10d` |
| `proofs/human-decision-application/ymd2ord-r7/external-event.retrieval-recorded.json` | `f959e0429b84e0f4017cd519f683fe4d8afb32e55f8ea28d8446eaddae6a8a01` |
| `proofs/human-decision-application/ymd2ord-r7/requirements.after.json` | `929fc72bcb4b63e3968a89735554f34595c23a0d6368849cf6ee75d3db8bdfb6` |
| `proofs/human-decision-application/ymd2ord-r10/application.json` | `140408dfeb516a54eec08c94168aefc29bba5010a0132944600e06d6fc113238` |
| `proofs/human-decision-application/ymd2ord-r10/external-event.retrieval-recorded.json` | `4db272f1d9a2bdfd03505b09e9d8716a9192f2e28f8eb863e36152bee6f79d7d` |
| `proofs/human-decision-application/ymd2ord-r10/requirements.after.json` | `929fc72bcb4b63e3968a89735554f34595c23a0d6368849cf6ee75d3db8bdfb6` |
