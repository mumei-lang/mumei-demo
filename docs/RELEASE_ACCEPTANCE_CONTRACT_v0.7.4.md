# v0.7.4 release evidence acceptance contract

This contract is normative for evidence presented as v0.7.4 readiness.
It governs what a consumer may conclude from release evidence, not how a
producer implements verification. Acceptance is always for a named claim
about pinned inputs and within a stated scope; it is not blanket approval
of a release, deployment, or migration.

The producer generates the evidence. The consumer is the person or system
deciding what the evidence supports, using checks the producer cannot control.

## Threat model

- A producer can control its source selection, artifacts, reports, local
  clocks, and execution logs. A compromised producer or artifact channel
  can substitute bytes, omit or replay evidence, or misstate what a verifier
  proved. Honest mistakes such as stale inputs, schema drift, and overly
  broad claims must also be detectable where the checks cover them.
- Producer-controlled computation alone cannot rule out wholesale history
  regeneration. A producer can regenerate a mutually consistent log,
  digests, and timestamps. A consumer-held expected chain head protects
  the pinned prefix against replacement; an independently verified witness
  can establish only the time or publication properties its own trust
  model supports. A producer timestamp is not independent time evidence.
- The consumer must obtain expected identities, revisions, and trust roots
  independently of the evidence under test. Re-verification assumes a
  consumer-controlled environment and a trusted verifier, its dependencies,
  and the semantics it checks. Where a witness is relied on, the consumer
  must identify the external trust root and report its limitations.
  Compromise of those roots or the consumer's environment is not resolved
  by the evidence pack.
- An absent or expired witness demotes only the time-authenticity grade; it
  is not a verification failure. A claim requiring independently witnessed
  time remains `not_established` without that witness. A supplied witness
  that fails validation cannot support the time claim. Neither situation
  changes a correctness verdict.

## Acceptance decisions

Record a decision per claim, not just per artifact or workflow:

| Decision | Required interpretation |
|---|---|
| `accept` | The consumer has checked the required bindings and evidence, and the evidence supports the exact claim under the declared scope, assumptions, and trust roots. |
| `reject` | A required check failed: for example, a supplied artifact has a mismatched digest, an unrecognized schema, invalid claimed provenance, or evidence that contradicts the claim. |
| `not_established` | A required edge or check is missing, unavailable, unsupported, or inconclusive. The claim must not be accepted, but absence is not a counterexample or a failed integrity check. |

These decisions do not rename artifact schema fields or override a
verifier's recorded verdict. For example, a trust report's `ok` can
coexist with entries in `edges_not_established`. A passing digest check
does not discharge a missing proof obligation.

## Evidence classes and non-promotion

| Evidence | What a consumer may conclude |
|---|---|
| Proof (`semantic_equality` for a proved equality edge) | The checked conclusion follows in the verified model and scope, under the stated premises. Proof of a model is not proof of host-code correspondence. |
| Finite observation (`finite_observation`) | The recorded inputs or bounded cases produced the recorded results. Sampled replay, mutation controls, and bounded checks do not establish unbounded correctness. |
| Assumption (`assumed_correspondence` for a mapping) | The claim depends on an unproved premise. The premise must be disclosed, not reported as proved. |
| Unsupported (`unsupported`) | The claim is outside the available method's coverage and remains unestablished. |

Keep these classes separate. `content_identity` binds bytes, not their
meaning. `translation_validation` supports only its stated correspondence
and bounds. A `producer_declared` assertion remains producer-declared even
when its structure and digest match or a policy explicitly accepts it on
trust. No successful check promotes a weaker edge into proof.

## Audit lanes

Classify each finding by how its evidence was obtained, not by the run's
name or the SARIF severity. The default audit gate treats the finding tiers
as follows:

| Finding tier | Default policy |
|---|---|
| `verified_defect_evidence` | Eligible for defect gating |
| `llm_hypothesis` | Report only |
| `spec_quality` | Report only |
| `unsupported_extraction` | Report only |
| `environment` | Report only |
| `spec_refinement_candidate` | Report only |

The gate can also reject deterministic refutations that have no projected
finding row. Operational or extraction failures can still exit with an
error; that is not a verified finding. Legacy exit behavior is not a
substitute for tier-aware evidence acceptance.

An LLM-only finding must never enter the verified lane. A solver result
about an LLM-influenced model remains a hypothesis about the host code
unless separate, independently verified evidence establishes the claim.
That evidence is reported on its own basis, not as a promotion of the
hypothesis. Deterministic source analysis and native replay can produce
their own verified findings even in an LLM-enabled run. SARIF `level` is
not `mumei:evidence_tier`; an `error` level does not make a hypothesis
verified.

## Digest pins and consumer re-verification

1. Producers must publish an immutable source revision, the tool or
   verifier revision, the inputs and invocation needed for checking, and
   SHA-256 pins for the exact raw artifacts supporting the claim. Every
   measurement report in `docs/analysis/` must include a dedicated
   digest-pin section listing each raw result used to derive its figures.
   Published evidence must not contain credentials or secret values.
2. For a runbook that pins a merge patch, record
   `patch_digest_input = git diff --binary --full-index <merge>^1 <merge>`
   and the SHA-256, byte count, and Git blob SHA of that exact byte stream.
3. The consumer must retrieve the pinned inputs and re-verify without
   producer cooperation: recompute the pins over the original bytes,
   validate the declared schema and bindings, and rerun the claimed checks
   or validate independently checkable proofs and witnesses. Use the
   published commands and consumer-controlled trust anchors, not a fresh
   producer assertion, to decide what was reproduced. Report separately
   what was only digest-checked, what was replayed, and what could not be
   reached. Do not accept a semantic claim based on digest agreement alone.

## Governing contracts

- Core: [Verification-Native architecture and acceptance contract](https://github.com/mumei-lang/mumei/blob/develop/docs/VERIFICATION_NATIVE.md)
  and [object translation acceptance](https://github.com/mumei-lang/mumei/blob/develop/docs/DESIGN_OBJECT_ACCEPTANCE.md).
- Agent: [Audit contract](https://github.com/mumei-lang/mumei-agent/blob/develop/docs/AUDIT_CONTRACT.md)
  and [tier validator](https://github.com/mumei-lang/mumei-agent/blob/develop/agent/audit_tier_validation.py).
- Demo: [Evidence edge taxonomy](EVIDENCE_EDGE_TAXONOMY.md),
  [clock authenticity policy](CLOCK_AUTHENTICITY_POLICY.md), and
  [trust report layout](schemas/evidence-trust-report-v1.md).
