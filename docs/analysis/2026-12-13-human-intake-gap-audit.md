# Human intake gap audit — 2026-12-13

**Question:** Can the same human judgment be collected in a terminal, through
an agent or chat, or from GitHub without giving the transport authority over
the decision? This is a qualitative audit of code paths and artifact
contracts, not a measurement report. It reports no measured counts, rates,
or timings and records no respondent answers.

## Findings and disposition

| Gap at audit time | Evidence and disposition |
|---|---|
| **Agent mixed-mode promotion.** The refinement loop passed mode and human-decision flags through together. Explicit approval was evaluated ahead of the provisional guards; a synthetic mixed input could produce `human_approved` / `apply_production` even when the change weakened the specification. | [mumei-agent#1734](https://github.com/mumei-lang/mumei-agent/pull/1734) fixed the producer and CLI boundary. Auto inputs cannot claim a human decision or approval; explicit approval stays on the independent `human_required` path. The provisional weakening guard still applies. |
| **Consumer mixed-mode promotion.** The consumer could treat a record claiming both `auto_provisional` and `human_approved` as approved evidence. | [mumei-audit-consumer-pilot#419](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/419) fixed the consumer boundary independently. Mixed claims fail closed even when provisional iteration is enabled. Accepting a provisional record for iteration is not accepting it for production. |
| **Transport and validation were separate from the terminal wizard.** Terminal confirmation only acknowledged a draft digest. Channel intake could transport answer bytes and I1 could record an external report, but neither by itself ran the workflow's fixed validator or captured an explicit statement based on it. | [mumei-demo#912](https://github.com/mumei-lang/mumei-demo/pull/912) adds closed-world transcript replay, fixed validator dispatch, and a digest-bound statement. Missing answers are never inferred; private coordinator validation stays separate from reviewer-visible intake. A generic I1 seal is still provenance, not proof that a fixed workflow validator ran. |
| **Release go/no-go had no dedicated record.** Adjudication intake and migration commands were not substitutes for a maintainer release decision. | [mumei-demo#914](https://github.com/mumei-lang/mumei-demo/pull/914) adds a standalone sheet, packet and validator. [#919](https://github.com/mumei-lang/mumei-demo/pull/919) adds completion integration; use the standalone workflow on checkouts without it. A validated or sealed sheet does not verify signing policy, sign anything, or authorize release or production. |
| **Migration decisions require a different kind of evidence.** An answer in chat is not the policy-checked external event needed by migration ingestion. | Keep the [GitHub command path](2026-12-04-human-decision-ingestion.md) separate. Chat and agents may relay or help prepare input, not substitute for the authorized actor or the exact event. |

## Boundary to preserve

Under [mumei#1713 §2](https://github.com/mumei-lang/mumei/issues/1713),
machine candidates and provisional results never become human judgment or
production acceptance. Weakening is rejected in provisional mode even when
someone tries to attach an approval-shaped claim. Intake only records the
respondent's statement against the sheet, challenge nonce, and validation
record. It cannot establish identity, independence, verdict truth, approval
or production adequacy. GitHub comments are not allowed for Track A or T7 C2;
private storage metadata is not permission to publish material.

The [operator guide](../human-intake-operator-guide.md) gives the commands.
The [pending questions](../pending-human-judgment.md) distinguish work that
can be asked now from work gated on a real reviewer, a private seed, an
external event, or a maintainer action.
