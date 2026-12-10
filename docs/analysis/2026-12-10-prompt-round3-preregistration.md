# Pre-registration: prompt round 3 — successful-result invariant separation (2026-12-10)

Status: **pre-registered before implementation and before any measurement of
this round**. Content freezes at merge. Amendments apply to future rounds
only. This design follows the residual-mechanism analysis in
`2026-12-10-prompt-round2-residual-mechanism.md`; it does not use any round-3
outcome data because none exists at registration time.

## Question

Does explicitly separating successful-result invariants from acceptance
promises reduce raw false acceptance below the round-2 refined prompt, while
preserving fixed-side provability?

## Mechanism hypothesis (fixed)

Prompt round 2 removed the compositional callee-precondition regression but
left raw false acceptance at mean 1.4/71 in arm B. The residual rows recur
where requirements contain both:

1. a property of any successful returned result; and
2. a narrower input region that must be accepted.

The hypothesis is that single-pass contract generation often reuses the
acceptance region as an input antecedent for all output correctness, or
shrinks `requires` to that region. A buggy implementation can then return
`ok` outside the acceptance region without violating any output invariant.
The intervention targets that role confusion generally; it names no specimen,
function, defect, or benchmark case in the prompt.

## Arms (fixed)

- **Arm A — control**: the round-2 refined `CONTRACT_SYSTEM` bytes exactly
  as measured in prompt round 2, content hash `2c7a4b1d1b47d493`.
- **Arm B — successful-result invariant separation**: arm A plus exactly
  this additional paragraph, with no other intentional prompt-text change:

> Separate successful-result invariants from acceptance promises. If the written requirement states a property of a returned result without restricting that property to valid inputs, encode it for every successful result (normally `result.ok => ...`) and never place it behind an input-validity antecedent. Acceptance promises of the form "every input satisfying the stated condition is accepted" only require success on that condition; they do not make output correctness conditional on it. If invalid inputs are unspecified, leave rejection unspecified rather than inventing it, but never use that silence to excuse a successful result from the stated output properties.

The exact merged prompt bytes are part of the implementation PR. Their
content hash is recorded in the results document and in every artifact. If
the implementation diff contains any prompt-text drift beyond inserting this
paragraph, the round is void before measurement starts.

## Procedure (fixed)

- **N = 10 rounds per arm**, interleaved `A B A B ...`, arm A first within
  each round. N is fixed before measurement and is never extended after
  outcomes are visible. N = 10 is chosen because round 2's paired effect
  size was below the resolution of N = 5; doubling the paired sample reduces
  the standard error by about 29% under the same variance model, while
  remaining bounded in cost and runtime.
- Same 71-case corpus, user template, harness, verifier binary build
  configuration, model (`openai/gpt-6-luna` via OpenRouter), and temperature
  0 for both arms. Arms in the same round may run concurrently in separate
  worktrees; rounds are never reordered, repeated, or discarded after
  outcomes are visible.
- The harness commit is identical for both arms except for the controlled
  prompt-text substitution needed to reconstruct arm A. Any other harness
  difference voids the round before outcomes are interpreted. Before the
  first round, record the exact mumei-demo commit, mumei commit/version,
  verifier binary sha256, Z3 library path/version where available, model,
  endpoint host, temperature, and whether a provider key was set. The key
  value is never recorded.
- Exactly one disclosed retry of an operationally failed round is permitted.
  A second operational failure records the round as `not_measured`. An
  operational failure means the runner exits without a complete parseable
  artifact, the artifact is missing, or a provider/transport error prevents a
  case result object from being produced. Malformed model content, weak
  contracts, verifier refutations, timeouts, and other unfavorable but
  complete results are measurement outcomes, never operational failures.
  Retries are whole-round retries; partial round data are vendored as failed
  operational evidence and are never mixed into the retried artifact.
- Before the first generation call, capture a minimal OpenRouter preflight
  probe, including HTTP status and raw response bytes with authorization
  material absent. Measurement may start only on HTTP 200. The preflight
  artifact is vendored and sha256-pinned in the results document. A non-200
  preflight means the round does not start; it is not a measurement outcome.
- Each generation artifact must record the provider response body top-level
  `id` as `llm_response_id` when present, and the response header
  `x-request-id` as `llm_request_id` when present; absence of either field
  is recorded explicitly. Raw provider secrets are never recorded. This is
  forward-looking evidence-chain capture only; it does not claim recovery of
  historical `llm_request_id` chains.
- Every round artifact is vendored byte-for-byte immediately after generation
  and before later runs can overwrite regenerable paths. The results document
  pins sha256 and byte length for every artifact.

## Metrics (fixed)

- **Primary comparative metric:** per-round raw false acceptance counts,
  where a case counts exactly when `buggy.outcome == "proven"` regardless of
  the fixed-side outcome. Report round-paired differences `A - B`, the mean
  difference, and a bootstrap percentile interval (10,000 resamples, seed 0)
  over those paired differences.
- **Exit-target metric:** arm B mean raw false acceptance across the 10
  rounds. The operational target for this round is mean **≤ 1.0/71**; this
  mean-of-rounds reading is fixed here because individual 71-case rounds are
  integer-valued and noisy. It is not a reclassification of prior results.
- **Guardrail:** per-round both_right counts, where both_right means
  `buggy.outcome == "refuted"` and `fixed.outcome == "proven"`. Mean
  regression of arm B relative to arm A must be ≤ 2 cases.
- **Secondary mechanistic report:** offline antecedent-vacuity mutation
  survival, using the operator family already validated for the prompt-round
  series, reported per arm as survived/killed/invalid counts. It is
  mechanistic evidence only and never substitutes for the primary outcome.
- **Secondary syntactic report:** per-round incidence of generated artifacts
  carrying at least one `domain_evidence` row of kind
  `guarded_ensures_exclusion` with `consequence_is_positive_ok == true`.
  This counts positive correctness behind input guards as syntactic incidence,
  not as proof of vacuity, because an independent unconditional invariant may
  also exist. It is descriptive only and is never a gate.

## Reading rules (fixed)

1. Arm B mean raw false acceptance is ≤ 1.0/71 and the guardrail holds:
   **exit target met for this configuration at this design**. The paired
   interval is then reported separately: exclusion of 0 supports an
   additional reduction over the control; inclusion of 0 means the
   intervention effect is not established even though the configuration met
   the numerical target.
2. Primary comparative interval excludes 0 in the direction of reduction but
   arm B mean remains > 1.0/71, with guardrail held: reduction supported but
   **exit target not met**.
3. Primary comparative interval includes 0 and arm B mean remains > 1.0/71:
   no additional reduction claim and **exit target not met**.
4. Guardrail broken (mean both_right regression > 2): **mixed outcome** even
   if false acceptance falls; never a success claim.
5. Primary interval excludes 0 in the direction of increase: intervention
   backfired; report as-is.
6. Secondary mechanistic or syntactic reports may explain the primary result
   but cannot upgrade, downgrade, or rescue it.

## Non-goals and boundaries (fixed)

- No specimen, defect catalog, reference port, adjudication, verifier, or
  corpus changes are part of this round.
- No re-adjudication of historical outcomes.
- No pooling with earlier rounds to manufacture significance.
- No success, correctness, semantic equivalence, extraction fidelity,
  adequacy, approval, productivity, or outcome-quality claim follows from
  this benchmark. It measures generation quality under fixed prompts only.
- The measurement ends after 10 rounds per arm regardless of what the data
  shows.

## Results recording

Results go in `docs/analysis/2026-12-10-prompt-round3-results.md` (dated by
measurement completion if necessary) with the artifact pins required above,
plus a concise update to the contract-benchmark residual tracker. The results
document must distinguish verified byte-level facts, recomputed statistics,
and inference.
