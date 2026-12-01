# End-to-end chain evidence demonstration on post-#1616 develop

Date: 2026-12-01. Binary: `mumei 0.7.2+policy64` built from mumei-lang/mumei develop at `1ac33832` (includes the emission-triple pin #1616 and the release smoke gate #1619).

## What was demonstrated

The full evidence chain — audit pack → reviewed contract → verification → proof certificate → native bundle → machine-TV acceptance → execution log — produced with a develop source build, then independently re-verified link by link.

### 1. Emission triple pin is effective

`native-bundle build` emits IR whose `target triple` is the pinned canonical `x86_64-pc-linux-gnu` in both the chain bundle and the retained bench bundle, regardless of host libc variance. This is the property that makes the evidence platform-deterministic and that the v0.7.2 musl artifact lacked (mumei-lang/mumei#1614).

### 2. Chain evidence production (`scripts/run_chain_evidence.py`)

Produced artifacts: `chain.mm`, `chain.proof.json`, `execution-log.jsonl`, `bundle/` (native-bundle.json, proof-cert.json, program.ll, program.o, program), `evidence.json`, `verify-result.json`, `machine-tv.json`, `audit-reference.mm`, `audit-pack/` (mumei-agent audit output), `bench/` (retained machine-TV case bundle). Machine-TV object acceptance: `acceptance: evaluated, accepted: true`.

### 3. Independent verification (`scripts/verify_chain_evidence.py --mumei-bin <develop binary>`)

All 14 evidence links replay and verify: zero failures. Notably `native_bundle_verify` (replay accepted), `strict_audit_reference_certificate` (audit reference proof certificate revalidated), and `bench_accept_object` (retained benchmark bundle acceptance replay accepted) all pass with the develop binary.

### 4. Honest bounds

The `links_not_established` list (12 entries) is unchanged and still accurate: the execution-log verdict is not bound to the certificate, descriptors in this slice are unsigned (bound by digests and replay), the bench covers one retained case rather than the full corpus, and there is no witnessing or clock authenticity. These are documented evidence-surface limits, not defects.

### 5. Continuous lane first fire

The weekly execution-chain lane fired for the first time via its schedule event (2026-11-30T16:54 UTC, run 46467304928, conclusion success): 3 chain records appended from genesis, head published to the ledger (`lane: ci-weekly`), lane verification wall time 41 ms. The earlier non-firing was scheduler delay after workflow re-registration, not a structural defect.

## Consequence for v0.7.3

With the pin merged, a release artifact built from develop will emit the same pinned triple and the same chain evidence is expected to reproduce from the packaged artifact. The release workflow now gates exactly this property (mumei-lang/mumei#1619 artifact-smoke), so a regression fails the release before upload rather than reaching consumers.

## Reproduction

```bash
cargo build --release   # mumei @ develop, LLVM_SYS_170_PREFIX=/usr/lib/llvm-17
python3 scripts/run_chain_evidence.py --mumei-bin <mumei> \
  --mumei-agent-repo <mumei-agent> --mumei-agent-python <venv-python> \
  --output /tmp/chain-evidence-final
python3 scripts/verify_chain_evidence.py /tmp/chain-evidence-final \
  --mumei-bin <mumei> --json
```
