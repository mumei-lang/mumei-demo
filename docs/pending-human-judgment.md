# Pending human-judgment questions

Snapshot for 2026-12-26. Recheck the linked records before asking anyone to
answer; this page is neither an approval ledger nor proof that a task is
still open. No answers are supplied here. Start with the
[operator guide](human-intake-operator-guide.md) and use one question at a
time in the terminal or an appropriate private channel (including Devin chat
where access is permitted). A relay should never infer a missing answer.

## Current evidence and resolved decisions

- [Mumei v0.7.7](https://github.com/mumei-lang/mumei/releases/tag/v0.7.7)
  was published on 2026-12-24 (UTC). Its tag and publication decisions are
  no longer pending. The next patch is v0.7.8.
- The [cross-project roadmap](https://github.com/mumei-lang/mumei/blob/develop/docs/CROSS_PROJECT_ROADMAP.md#semantic-depth-follow-up-stages)
  records delivery of the initial S1–S5 scope. Follow-up work deepens those
  stages; it does not reopen the initial stages.
- [Lane D](analysis/2026-12-26-lane-d-practical-field.md) measured six
  historical bug-fix pairs (12 variants). The deterministic audit detected
  0/6 historical defects; standalone `extract-spec` extracted 0/12 in the
  recorded no-LLM run. Handwritten contracts refuted both buggy projections
  and proved both fixed projections for the two in-profile cases. These are
  pilot results, reported separately from Lanes A–C with no combined score.
- The [external-verifier adoption review](analysis/2026-12-24-external-verifier-adoption-review.md)
  records 32/32 controls matching the expected matrix (one valid chain and
  31 negative cases) in a run configured with pinned real Ethos. Some
  cases fail closed before the checker runs. CI still uses a stand-in; the
  recorded run does not approve adoption or change default routing.
- The [migration decisions](https://github.com/mumei-lang/mumei-demo/issues/932)
  were recorded and applied: P6 and L3 were rejected; L5, R7, and R10 were
  accepted as decisions but remain unformalized. The separate ymd2ord
  review was [posted as approved](https://github.com/mumei-lang/mumei/issues/1712)
  and is not a substitute for formalizing R7 or R10.

## Pending questions

| Question for the human | How to get the packet | Last recorded blocker |
|---|---|---|
| **Starlette positive control:** how should the required rows be adjudicated against their cited evidence? | [Positive-control generator](human-intake-operator-guide.md#starlette-and-werkzeug-positive-controls), with `target=starlette`. | [Closeout](analysis/2026-12-12-starlette-positive-control-closeout.md): independent operator judgment is outstanding; the machine run does not supply the answers. |
| **Werkzeug positive control:** how should the required rows be adjudicated against their cited evidence? | [Positive-control generator](human-intake-operator-guide.md#starlette-and-werkzeug-positive-controls), with `target=werkzeug`. | [Closeout](analysis/2026-12-13-werkzeug-positive-control-closeout.md): independent operator judgment is outstanding; the machine run does not supply the answers. |
| **Track A stage 1:** what are the independent blinded verdicts? | The coordinator distributes the private reviewer-safe bundle described in the [readiness report](analysis/2026-12-11-track-a-adjudication-distribution-readiness.md), or uses the [generation and packaging commands](human-intake-operator-guide.md#track-a-stage-1--blinded). | Distribution is prepared; [independent human evaluation](https://github.com/mumei-lang/mumei-demo/issues/938) remains outstanding. No public comments. |
| **Track A stage 2:** what is the adjudication after unblinding? | [Generate the stage 2 template](human-intake-operator-guide.md#track-a-stage-2--unblinded-adjudication-still-private) from the verified stage 1 seal. | Cannot start before the matching stage 1 session is sealed. Still private after unblinding. |
| **T7 C2 (when resumed):** after blinding, how should each case be classified and judged? | [Generate from a private human-authored seed](human-intake-operator-guide.md#t7-c2--blinded), then package the reviewer material. | The maintainer [deferred T7 C2](https://github.com/mumei-lang/mumei/issues/1712#issuecomment-7724702515); [W0-5](https://github.com/mumei-lang/mumei/issues/1769) tracks the release-readiness wording. A real cohort and independent verdicts are still needed to measure it. Rehearsal data is not a substitute. No public comments. |
| **External verifier:** is there a concrete use case that warrants moving beyond the pilot? | [Adoption review and decision criteria](analysis/2026-12-24-external-verifier-adoption-review.md#推奨する判断基準). | The review recommends keeping the pilot and leaving the default route unchanged. Adoption criteria are not all met; any default-route opt-in is a separate decision. |

## Non-blocking release deferrals

Track A stage 1/2, T7 C2, live Sigsum, and production acceptance were
treated as non-blocking for v0.7.7, as recorded in the
[release handoff](analysis/2026-12-23-v077-maintainer-release-handoff.md#7-remaining-non-release-work-after-publication).
Publication does not establish Track A verdicts, T7 C2 results,
[live Sigsum witnessing](https://github.com/mumei-lang/mumei-demo/issues/468),
or production acceptance. For v0.7.8, recheck the exact release context
before requesting any maintainer decisions; do not reuse the v0.7.7 decision
sheet.
