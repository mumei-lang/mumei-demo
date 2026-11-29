# Phase A execution chain: measured consumer detection value

2026-11-30. Quantitative measurement of what the Phase A append-only execution log ([mumei#1563](https://github.com/mumei-lang/mumei/pull/1563)) plus the consumer checker (#396) actually detects, as input to the parent's Phase B/C (witnessing / external anchoring) investment decision. Measurement script: `scripts/measure_execution_chain_value.py` — builds a real 50-entry chain by repeated `mumei verify` runs and applies each tamper class. Results below are reproducible, not estimates.

## Tamper detection matrix (real chain, 50 entries)

| tamper class | detected? | mechanism |
|---|---|---|
| removal (middle) | **yes** | successor's `prev_chain_digest` no longer matches |
| removal (first) | **yes** | genesis linkage broken |
| insertion (duplicate splice) | **yes** | successor linkage broken |
| reorder (adjacent swap) | **yes** | linkage broken in both directions |
| field tamper — `verdict_digest` | **yes** | entry digest recomputation mismatch |
| field tamper — `input_digest` | **yes** | same |
| field tamper — `prev_chain_digest` | **yes** | same |
| **tail truncation (remove last entry)** | **no → yes when pinned** | the remaining prefix is a perfectly consistent chain |
| **rollback to prefix** | **no → yes when pinned** | same — a prefix of an honest chain is indistinguishable from a complete shorter honest chain |
| wholesale regenerated history | **no** (by construction) | attacker with producer access recomputes a fully consistent chain over fabricated entries |

Detection of the first seven classes is 7/7 on the real log. The three undetected classes share one root cause: **the chain is witnessless** — nothing outside the chain vouches for what the head should be.

## The cheapest mitigation is already built — it needs no Phase B

Tail truncation and rollback become detectable the moment the consumer pins the head digest out-of-band: `check_execution_chain.py --expect-head` already implements exactly this. The practical consequence for evidence-pack consumers: **record the chain head in the pack manifest at pack creation time**. A later truncation or rollback then fails verification because the presented head no longer matches the pinned one. This closes two of the three gaps at zero upstream cost — it is a consumer-side operational control, not a witnessing protocol. Wholesale history regeneration remains undetectable by design; only witnessing/anchoring (Phase B/C) addresses it.

## Operational cost (measured)

| metric | value |
|---|---|
| log growth | ~452 bytes per verification entry, append-only jsonl |
| consumer chain verification, 50 entries | ~1.0 ms (sha256 chain recomputation, linear) |
| upstream `mumei execution-log verify-chain` | consistent with consumer checker on the same real log (head digest byte-identical) |
| per-verify producer overhead | not measurable above noise in this probe (verify itself dominates) |

Verification cost is negligible at any realistic lane size — even a 10⁴-entry chain is a ~200 ms one-pass recomputation and could be incremental. Cost is not a factor in the Phase B/C decision.

## Threat summary and recommendation

**Phase A alone prevents**: post-hoc editing of the recorded verification history (any removal/insertion/reorder/modification inside the chain) — the "silent ledger alteration" threat — and forces any tampering to be a wholesale regeneration, which destroys the value of the producer's accumulated history as evidence of sustained practice.

**Phase A alone cannot prevent**: truncation/rollback presented as complete (mitigated consumer-side at zero cost via pinned head), wholesale regenerated history (needs external anchoring), false entries honestly chained (a producer can verify garbage faithfully — chain integrity says nothing about input correctness; that is what the verdict digests and reproducible re-verification are for), and timestamp fabrication (producer-declared, as established in the clock-authenticity policy).

**Recommendation to the parent's Phase B/C decision**: the marginal value of Phase B witnessing over Phase-A-plus-pinned-head is exactly one threat class — wholesale regeneration by the producer or someone with producer-equivalent access. Whether that justifies the investment depends on the consumer threat model: for evidence packs consumed once at review time with the head pinned in the manifest, Phase A + pinning is arguably sufficient; for continuous/CI consumer lanes where the producer is itself the adversary, only external anchoring helps. A cheap intermediate before full Phase B: periodic head publication into any append-only consumer-controlled medium (CI artifact, git notes, the evidence pack manifest history) — this is witnessing-lite with existing infrastructure and no upstream change.

## Implementation follow-up (same day, pinning control landed)

The parent accepted the recommendation and the zero-cost control is now implemented:

- **Pack creation** (`build_ci_evidence_pack.py`): when a workspace execution log is carried into the pack, its chain head and record count are pinned into `execution-chain-head.json` (`mumei-demo.execution-chain-head/v1`), travelling as a closed-world exception beside the log. An inconsistent workspace log now fails the build outright rather than being packed.
- **Pack verification** (`verify_ci_evidence_pack.py`): the presented log's recomputed head and length must match the pin — a mismatch raises `execution chain truncated or rolled back` and the pack is rejected. The pin is additive-optional for backwards compatibility with pre-pinning packs; a present-but-mismatching pin is always fatal.
- **Witnessing-lite skeleton** (`scripts/publish_execution_chain_head.py`): publishes heads to a consumer-controlled append-only jsonl ledger (usable for CI artifacts or git-tracked lanes), refusing to publish inconsistent chains. No upstream change.

Measured matrix update with the pin in place (`measure_execution_chain_value.py` output): `truncate-tail-pinned` and `rollback-prefix-pinned` both flip from undetected to **detected** — the only remaining witnessless gap is wholesale regenerated history, the single threat class that is Phase B/C's marginal value.
