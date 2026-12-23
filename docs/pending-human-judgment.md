# Pending human-judgment questions

Snapshot for 2026-12-13. Recheck the linked records before asking anyone to
answer; this page is neither an approval ledger nor proof that a task is
still open. No answers are supplied here. Start with the
[operator guide](human-intake-operator-guide.md) and use one question at a
time in the terminal or an appropriate private channel (including Devin chat
where access is permitted). A relay should never infer a missing answer.

| Question for the human | How to get the packet | Last recorded blocker |
|---|---|---|
| **Starlette positive control:** how should each row and its cited evidence be adjudicated? | [Positive-control generator](human-intake-operator-guide.md#starlette-and-werkzeug-positive-controls), with `target=starlette`. | [Closeout](analysis/2026-12-12-starlette-positive-control-closeout.md): independent operator judgment is outstanding; the machine run does not supply the answers. |
| **Werkzeug positive control:** how should each row and its cited evidence be adjudicated? | [Positive-control generator](human-intake-operator-guide.md#starlette-and-werkzeug-positive-controls), with `target=werkzeug`. | [Closeout](analysis/2026-12-13-werkzeug-positive-control-closeout.md): independent operator judgment is outstanding; the machine run does not supply the answers. |
| **Track A stage 1:** what are the independent blinded verdicts? | Coordinator distributes the [reviewer-safe bundle](analysis/2026-12-11-track-a-adjudication-distribution-readiness.md), or uses the [generation and packaging commands](human-intake-operator-guide.md#track-a-stage-1--blinded). | Distribution is prepared; real independent blinded answers are still needed. No public comments. |
| **Track A stage 2:** what is the adjudication after unblinding? | [Generate the stage 2 template](human-intake-operator-guide.md#track-a-stage-2--unblinded-adjudication-still-private) from the verified stage 1 seal. | Cannot start before the matching stage 1 session is sealed. Still private after unblinding. |
| **T7 C2:** after blinding, how should each case be classified and judged? | [Generate from a private human-authored seed](human-intake-operator-guide.md#t7-c2--blinded), then package the reviewer material. | [mumei#1712](https://github.com/mumei-lang/mumei/issues/1712): not measurable until a separate human authors the private cohort seed, the real cohort is built, and independent humans return verdicts. Rehearsal data is not a substitute. No public comments. [Non-blocking release deferral](#non-blocking-release-deferrals). |
| **Migration P6, L3, L5, R7, R10:** what does the authorized decision-maker decide for each open row, and why? | [Generate or check the row packets](human-intake-operator-guide.md#migration-decisions-use-a-separate-github-command). See row links below. | Prior `defer` was applied; it did not close the rows. Chat can help prepare the decision, but an authorized GitHub event is required. |
| **Separate ymd2ord human review:** what is the review outcome for the item tracked in [mumei#1712](https://github.com/mumei-lang/mumei/issues/1712)? | Start with the review materials linked in that issue; there is no dedicated completion packet generator for this review in the current guide. Do not use the R7/R10 packets as substitutes. The review is not built into the v0.7.7 release packet; if the maintainer considers it release-relevant, add it explicitly through `additional_prerequisites` in the exact release context. | The review is reported unposted. Recording a release prerequisite decision does not post or complete it. |
| **v0.7.7:** should each unresolved prerequisite be explicitly accepted for this decision or deferred, and is the overall decision go or defer? | [Generate the pinned release packet and blank sheet, then use completion on `main`](human-intake-operator-guide.md#v077-release-decision). | The maintainer must supply explicit decisions and reasons. The built-in packet covers the v0.7.7 non-blocking deferrals; migration rows, the separate ymd2ord review, or any other release-relevant open item must be added explicitly through the exact context when needed. Signing-key custody confirmation, the signed tag, and publication are separate external actions, not answers the sheet can fulfill. See the [v0.7.7 release-readiness checklist](https://github.com/mumei-lang/mumei/blob/main/docs/RELEASE_READINESS.md) and [release verification policy](https://github.com/mumei-lang/mumei/blob/main/docs/RELEASE_VERIFICATION.md). |

Migration row threads and packet paths:

| Row | GitHub issue | Packet |
|---|---|---|
| P6 | [#582](https://github.com/mumei-lang/mumei-demo/issues/582) | [P6.json](../scenarios/real_migration_payment_ledger/decision_packets/P6.json) |
| L3 | [#808](https://github.com/mumei-lang/mumei-demo/issues/808) | [L3.json](../scenarios/real_migration_payment_ledger/decision_packets/L3.json) |
| L5 | [#809](https://github.com/mumei-lang/mumei-demo/issues/809) | [L5.json](../scenarios/real_migration_payment_ledger/decision_packets/L5.json) |
| R7 | [#810](https://github.com/mumei-lang/mumei-demo/issues/810) | [R7.json](../scenarios/real_migration_ymd2ord/decision_packets/R7.json) |
| R10 | [#811](https://github.com/mumei-lang/mumei-demo/issues/811) | [R10.json](../scenarios/real_migration_ymd2ord/decision_packets/R10.json) |

## Non-blocking release deferrals

Track A stage 1/2, T7 C2, live Sigsum, and production acceptance are
non-blocking release deferrals. Their completion is not required for v0.7.7
or subsequent version releases. This does not establish Track A verdicts,
T7 C2 results, live witnessing, or production acceptance.

Each non-blocking item still requires an answer on the current
[v0.7.7 decision sheet](human-intake-operator-guide.md#v077-release-decision).
To proceed while one remains unresolved, the maintainer records either
`accept` or `defer` with a reason. `accept` means explicitly accepting that
the item remains unresolved for this release decision, not declaring it
complete; `defer` records that the item remains deferred. Under the current
sheet rules, choosing `defer` for this built-in non-blocking item does not
prevent an overall `go`. The maintainer's overall decision and release
signing requirements still apply.
