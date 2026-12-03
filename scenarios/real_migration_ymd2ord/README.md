# Real migration golden path: `_CalendarOffset._ymd2ord`

This fixture is the first implementation slice of mumei-demo#475. It preserves the candidate selected in #473 and records the requirement-review state for `dateutil.tz._tzfile._CalendarOffset._ymd2ord`.

The contract is `mumei/ymd2ord.mm` — agent-drafted, machine-verified, never human-reviewed. It deliberately bounds the formal domain to integer years `1970..9999` and valid Gregorian month/day inputs. Invalid dates, Python `bool` input behavior, and earlier years are not silently modeled as host behavior; they are classified in `requirements.json`.

The finite host observations were collected from the pinned upstream dateutil source during candidate analysis. They cover epoch, pre-epoch, month rollover, leap/non-leap February rollover, century leap/non-leap behavior, and adjacent-date monotonicity. Rows outside the contract year domain remain finite observations only. Nothing here claims semantic equivalence between the Python host implementation and the agent-drafted Mumei atom.

`generated_weak_true_true.mm` is retained byte-for-byte as migration provenance. It is the original generated weak skeleton (`requires: true`, `ensures: true`) and is not adoption evidence. The evidence pack marks it `provenance_only` so a consumer can distinguish "the generator produced this artifact" from "this artifact supports migration correctness".

`requirements.json` now records the domain decisions behind the agent-drafted contract: month validity and valid Gregorian days are caller assumptions, valid-day handling is a deliberate refinement, and the year bound is a deliberate first-slice refinement informed by the arithmetic model.

A notable specification-refinement detail from this implementation slice: the first draft carried `719162` as the epoch ordinal, but direct source inspection shows `datetime.date(1970, 1, 1).toordinal()` is `719163`. The contract and fixture now use `719163`; mutation controls and correspondence observations guard this boundary.

Run the deterministic fixture check:

```bash
python3 scripts/check_ymd2ord_golden_path.py --output /tmp/ymd2ord-check.json
```

With a Mumei binary available, the test suite also verifies the contract and mutation controls.

Consumer re-check:

```bash
python3 scripts/verify_ymd2ord_evidence.py --json
```

The re-check recomputes the committed artifact digests, reruns the deterministic fixture checks, and reruns `mumei verify` when a binary is available. It also reruns the pinned mutation-control matrix, including the known insensitive valid-month-precondition mutation that is recorded as a fidelity gap. It reports `host_semantic_equivalence`, business/domain adequacy, and years before 1970 as not established, separates assumed constructor-invariant correspondence, and marks invalid-date host behavior unsupported rather than allowing those edges to remain implicit.

## Agent specification-quality evidence (additive)

`scripts/agent_spec_quality_ymd2ord.py` assembles agent-side specification-quality evidence for the agent-drafted contract using the sibling mumei-agent checkout: spec-validation, deterministic operator-mutation production, and the `mumei-agent.contract-fidelity/v1` artifact. It is additive evidence only:

- **fail closed**: without the sibling checkout or a verifier binary the artifact is written as `not_established` with a reason — never omitted, never fabricated, and the step still passes because availability is evidence inside the artifact, not a gate
- **never approval evidence**: provenance is `deterministic-generation`; the contract's human review happened outside any generated artifact, and the evidence-pack entry carries `adoption_evidence: false`
- **not digest-pinned**: generated content is environment-dependent, so the pack pins the producer script and the consumer re-derives and validates classification integrity (schema, status vocabulary, trust boundary verbatim) instead of a hash

### Relationship to the demo-local mutation matrix

The matrix in `mutation_controls.json` remains the golden-path acceptance control. The two measure overlapping but distinct sensitivity axes:

- the matrix uses hand-picked semantic mutations chosen for this migration's known risk areas — including the `accepted_fidelity_gap` row for the dropped valid-month precondition, which the agent producer cannot reproduce because it does not mutate requires clauses
- the agent producer uses systematic operator substitutions over body expressions, giving broad mechanical coverage no human selected

The valid-month precondition gap is a host/adequacy-side question by nature — it is about whether the contract matches host reality, not about internal sensitivity — so no mutation evidence can close it; it stays explicitly classified in the consumer report either way.

### What this integration does and does not add

It adds: independent mechanical confirmation that the agent-drafted contract is internally coherent, non-vacuous, and sensitive to operator-level behavioral changes; a machine-checkable classification consumers can re-validate.

It does not add: host semantic-equivalence evidence, business-domain adequacy evidence, or human approval. A `supported` classification would mean deterministic extraction plus positive solver evidence plus complete mutation sensitivity plus full requirement coverage — and even that says nothing about adequacy to business reality.


## Epoch ordinal refinement evidence

`agent_traceability_before_epoch_refinement.json` and `epoch_ordinal_refinement_review.json` preserve the `719162` → `719163` correction as machine-checkable specification-refinement evidence. The before artifact is explicitly retrospective reconstruction, with all approval states `unreviewed`; it must not be read as a historical artifact or as evidence that anyone approved the erroneous draft. The review artifact covers every requirement id and leaves the refinement itself `unreviewed` unless a future human decision is recorded explicitly with an actor.

The consumer re-check validates exact before/after linkage snapshots, complete requirement coverage, rationale and approval semantics, evidence references, and the boundary text. This establishes refinement-chain integrity only. It does not approve the correction, prove host semantic equivalence, or establish business-domain adequacy. See `docs/analysis/2026-12-03-ymd2ord-epoch-refinement-evidence.md` for the detailed boundary and the distinction from the valid-month fidelity gap.

## Producer edge-classification metadata (additive)

Each artifact in `evidence/pack.json` carries a `producer_classification` field, and the pack carries a `producer_metadata_note`. Per the design contract (mumei `docs/analysis/2026-12-03-producer-edge-metadata-contract.md`):

- the metadata is **`producer_declared` input, never independent evidence** — its entire value is semantic drift detection. It cannot upgrade or replace any consumer-pinned `edge_class`, cannot promote the weak `true/true` provenance artifact or any adoption scope, and says nothing about host semantic equivalence or business-domain adequacy
- the vocabulary and strength ordering are **consumer-pinned** in `scripts/evidence_edges.py`; `scripts/producer_edge_metadata.py` imports them rather than copying — a taxonomy change is a single-file, taxonomy-version event
- cross-check verdicts follow the contract mismatch matrix: agree / agree_conservative pass, `producer_overclaim` and terminal-absence positive claims fail, unknown vocabulary and malformed metadata fail closed, absence is `not_established` (pass with note)
- pinned-byte artifacts honestly claim `content_identity`; only the mutation matrix claims `finite_observation` because its rows are genuinely rerun through real verification. Nothing in this pack may honestly claim `translation_validation` or `semantic_equality` — an artifact doing so is producer overclaim and fails the golden-path check

The chain-evidence lane and consumer-pilot adoption of this metadata are deliberately out of scope here.

## Validation transition evidence

`epoch_ordinal_refinement_review.json` carries additive `validation_transitions`
(post-#1518 semantics) comparing specification-validation artifacts before and
after the epoch ordinal correction. The before-spec text is a *historical
reconstruction* — rebuilt from the refinement review's pinned clause text
(719163→719162 in ensures and body for internal consistency), not the
byte-original historical artifact. Both validation runs are contemporaneous;
no approval state is retroactively asserted. The honest result is `unchanged`
for all atoms: the correction did not alter internal consistency or vacuity —
it fixed semantic correctness of the constant, which validation cannot see.
This distinction is exactly why transition evidence is internal
specification-quality evidence only, never correctness evidence.
