# Golden path live LLM candidate-generation lane — design (docs-only, never execution)

Date: 2026-12-05. **Design draft for orchestrator review before any
implementation.** No lane implemented, no LLM execution proposed in CI, no
machinery changed. Input: user direction "demoでLLMをちゃんと使う" — the
golden path migration demo should demonstrate real LLM contract-candidate
generation, the way iteration-2 generation already does, because the live
generation→verification→human-review loop IS the product story. Nothing
here is a claim of correctness, adequacy, approval, or semantic equivalence.

## 1. Why this lane exists — the gap

The golden path migration demo (payment ledger, easter3, ymd2ord) currently
demonstrates contract adoption with **pre-authored** contracts. Iteration-2
generation machinery generates candidates with a live LLM behind an
explicit opt-in, but that machinery is measurement infrastructure, not the
consumer-facing migration story. The result: the consumer journey never
demonstrates the actual product loop — a user with legacy code, an LLM
proposing contract candidates, the verifier mechanically checking them, and
a human reviewing verified evidence. This lane closes that gap as an
**observation lane**: it demonstrates the loop end-to-end without making
any correctness claim about LLM output.

## 2. Lane placement — outside CI, explicit opt-in, observation-only

- **Never in CI.** CI is deterministic-fixture-only (`CI_FIXTURE_MODE=1`).
  LLM nondeterminism is structurally incompatible with CI determinism; the
  lane must not exist in any workflow file. Separation is mechanical, not
  conventional: no workflow references the lane entrypoint.
- **Explicit opt-in.** Consistent with the `--with-llm` permanent fix (#667):
  env presence of a provider key NEVER enters the LLM path. The lane
  requires an explicit flag (`--with-llm`) AND a configured provider key,
  failing closed with a clear message when the flag is passed without a
  key. Running without the flag produces the deterministic fixture-mode
  demonstration (pre-recorded candidates) — the lane is always runnable,
  the LLM is never implicit.
- **Observation lane, not a gate.** The lane has no pass/fail semantics on
  LLM output quality. It records what happened: candidates proposed,
  verification outcomes, human review decisions. A "bad" LLM round is data,
  not failure. Fail-closed applies only to machinery integrity (schema
  validation, evidence completeness), never to outcomes.

## 3. The demonstrated loop — payment ledger scenario

Actor flow, each step producing evidence bytes:

1. **Input**: the payment ledger host code + requirements (existing
   scenario artifacts — no new fixture surface).
2. **LLM candidate generation**: the LLM proposes contract candidates
   (requires/ensures clauses) for the ledger atoms. LLM output is
   **untrusted draft bytes** — the same safety principle as iteration-2
   generation: parsed as data, never executed as text, never trusted as
   correct, never fed into any execution path.
3. **Machinery verification**: each candidate is ported and verified with
   the real verifier (Z3-backed `mumei verify`). Verification outcomes are
   mechanical facts — proven/refuted/inconclusive per port variant.
4. **Human review handoff**: verified candidates + verification evidence
   are packaged for human review — the decision packet surface the golden
   path already uses. The human decides adoption; the lane never does.

The demonstration value is exactly the iteration-2 evidence-boundary
discipline applied to the consumer journey: the LLM proposes, the verifier
disposes mechanically, the human decides — and every artifact says which
role produced it.

## 4. Relationship to T7 real-consumer verification (#656)

T7 asks: what is honest evidence that a real consumer successfully adopted
the workflow? The live LLM lane is the strongest form of that evidence —
the consumer running the actual product loop, not a fixture replay. Design
affinity:

- lane output artifacts are consumer-journey evidence: generation
  transcript (redacted), verification outcomes, review decisions
- a consumer running the lane with their own provider key produces
  adoption evidence that fixture-mode never can — the LLM interaction is
  theirs, the verification is mechanical, the decision is theirs
- honest limitation recorded verbatim: LLM generation quality varies by
  model/provider/prompt iteration; the lane demonstrates the LOOP, never a
  quality guarantee

## 5. Safety principles (verbatim from iteration-2, restated for the lane)

1. LLM output is untrusted draft bytes — parse, never execute.
2. No secret values in prompts, logs, transcripts, or evidence bytes;
   transcripts are redacted before persistence.
3. The lane never writes outside its evidence directory.
4. Verification is the only correctness evidence; LLM confidence, LLM
   self-assessment, and human enthusiasm are not evidence.
5. The deterministic fixture mode remains the default demonstration path;
   the LLM lane is additive, never a replacement — a consumer without a
   provider key gets the full golden path without degradation.

## 6. Implementation sketch (post-review only)

- `scripts/run_golden_path_live_llm.py` — lane entrypoint, `--with-llm`
  opt-in mirroring #667 semantics, scenario selector, evidence directory
  output
- candidate generation reuses the iteration-2 generation adapter surface
  where possible — one LLM-interaction implementation, never two
- evidence schema: generation transcript (redacted) + per-candidate
  verification artifacts + review-decision ingestion pointer
- tests: hermetic only (mock provider bytes) — lane registration in the
  integration workflow pytest list covers machinery tests, never live LLM
- docs: golden path README section — what the lane demonstrates, what it
  never claims

## 7. Design review answers (orchestrator, 2026-12-05) — resolved

1. **Scenario scope**: payment-ledger migration主軸、1 atom束に限定し範囲最小化
   — implemented: the lane runs exactly one atom bundle (`split_cents` by
   default) against the vendored payment-ledger port bytes.
2. **Transcript redaction**: model output is persisted as untrusted bytes in a
   digest-pinned file; reports embed digest+byte_count+verification outcome
   only; full text is length-capped (`FULL_TEXT_CAP`) and included beyond the
   cap only on explicit opt-in (`--include-full-text`).
3. **Cost evidence**: model name, provider-reported token usage, and metering
   metadata are recorded per lane execution in the digest-pinned evidence
   artifact — observability only, never CI evidence.

Implementation: `scripts/run_golden_path_live_llm.py` + hermetic tests
(`tests/test_run_golden_path_live_llm.py` — mock transport bytes only, never
a live endpoint). Lane runs fixture-mode deterministically without
`--with-llm`; live mode requires the explicit flag AND a configured key.

## 7bis. Original open questions (for the record)

1. Should the lane support scenarios beyond payment ledger at introduction,
   or is payment-ledger-only the right scope? (Proposal: payment-ledger-only
   — the scenario has the most mature mutation-control evidence.)
2. Transcript redaction surface: full prompt+response redaction vs
   structured metadata-only recording? (Proposal: structured metadata +
   candidate bytes; full transcripts optional-opt-in, never default.)
3. Cost evidence: should the lane record token usage as adoption-cost
   evidence for T7? (Proposal: yes, when the provider reports it —
   consumer adoption cost is part of the honest evidence picture.)
