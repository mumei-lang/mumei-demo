# Execution chain: consumer verification specification

2026-11-30. Consumer-side specification for verifying the mumei execution chain log proposed in [mumei-lang/mumei#1556](https://github.com/mumei-lang/mumei/issues/1556) (historical execution transparency, Phase A). Skeleton implementation: `scripts/check_execution_chain.py`. This is the concrete consumer scenario the scoping analysis ([docs/analysis/2026-11-30-historical-execution-transparency.md](analysis/2026-11-30-historical-execution-transparency.md)) requires so the chain does not become dead metadata.

## What the consumer verifies

Given a distribution that carries an execution chain log (JSONL, one record per verify/build execution) and a claimed chain digest embedded in its evidence (Phase B), the consumer CAN verify, offline and without trusting the producer:

1. **Linkage**: every record's `prev_chain_digest` equals the running fold of all preceding records. Detects removal, insertion, reordering, rollback and single-record tampering of an honestly-begun chain.
2. **Schema**: every record has exactly `{prev_chain_digest, input_digest, verdict_digest, verifier_build, declared_at}`; digests are lowercase sha256 hex.
3. **Claim binding**: the fold of the whole log equals the chain digest the distribution claims.
4. **Verifier identity**: `verifier_build` values can be cross-checked against the verifier identity recorded in certificates and acceptance descriptors the consumer already re-verifies today.

The fold is specified as: `chain_digest(record) = sha256(prev_chain_digest_bytes || sha256(canonical_json(record)))` over a zero-digest genesis, canonical JSON being sorted keys with no whitespace. `scripts/check_execution_chain.py` implements exactly this and is upstream-independent: only the *extraction* of the log from a distribution changes when upstream lands, never the check.

## What the consumer must NOT conclude

- **Not witnessed time.** `declared_at` is producer-declared. The chain establishes *ordering* between executions, never absolute time (clock authenticity is structurally unsolvable without external trusted timestamping).
- **Not forgery-proof.** The chain is witnessless: a producer can fabricate an entire consistent history. A PASS reads "this history is internally consistent", never "this history happened". Wholesale-forgery resistance requires Phase C external witnessing, a deferred design decision.
- **Not verdict correctness.** The chain binds that *some* verdict was produced in order; whether the verdict itself is correct remains the job of the existing evidence-pack re-verification lane (`verify_ci_evidence_pack.py` with `--mumei-bin`), which this complements rather than replaces.

## Integration plan once upstream lands

1. mumei core emits the chain log and (Phase B) embeds `execution_chain_digest` in certificates/acceptance descriptors.
2. `build_ci_evidence_pack.py` copies the log into the pack; `verify_ci_evidence_pack.py` gains a chain stage that shells out to the checker and cross-checks the descriptor field.
3. Until then the checker ships with synthetic-fixture tests only (`tests/test_check_execution_chain.py`); no committed artifact changes, no upstream dependency.
