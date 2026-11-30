# Chain-evidence minimal pass

This first slice links one `.mm` source through `mumei verify --proof-cert`, a native bundle, a bundle-verification result, an `accept-object` machine-TV descriptor, and an independent consumer check. The consumer recomputes digests and joins from the files; it does not trust the claims in `chain-evidence.json`. The checker requires a mumei `develop` binary with #1600's consumed-input digests. No release tag is required.

Run from the repository root with a built mumei develop binary:

```bash
python3 scripts/run_chain_evidence.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --output /tmp/chain-real
python3 scripts/verify_chain_evidence.py /tmp/chain-real \
  --mumei-bin ../mumei/target/debug/mumei --json
```

The producer refuses a non-empty output directory. It removes the canonical `manifest.json` after `native-bundle verify` consumes it; the checker reconstructs the same manifest from the recomputed build ID and evidence digest. The verifier can run without a mumei binary for independent structural checks; supplying `--mumei-bin` additionally replays both strict certificate checks and `native-bundle verify` in a temporary copy, then compares the replayed `inputs` object with the stored one.

The closed artifact map contains exactly `chain.mm`, `chain.proof.json`, `execution-log.jsonl`, `bundle/native-bundle.json`, `bundle/proof-cert.json`, `bundle/program.ll`, `bundle/program.o`, `bundle/program`, `evidence.json`, `verify-result.json`, and `machine-tv.json`. A leftover `manifest.json` is rejected.

| Link | Digests or claims equated by the consumer |
|---|---|
| `artifact_digests` | Each required artifact-map digest equals the SHA-256 of its regular, non-symlink file; the map is a closed set. |
| `execution_chain` | Recomputed chain head equals `claims.chain_head`; `sha256(chain.mm)` occurs as an execution-log `input_digest`. |
| `certificate_source` | External and bundled certificate `(name, content_hash)` sets equal each other and the bundle record's source atom hashes; claimed certificate hashes equal the files' fields. |
| `bundle_source` | `sha256(chain.mm)` equals both `record.source.source_sha256` and `claims.source_sha256`. |
| `bundle_members` | Record digests for LLVM IR, object, certificate, and executable equal their member-file digests. |
| `build_id` | `sha256(native-bundle.json)` equals the chain claim, `verify-result.inputs.record_sha256`, evidence, and machine-TV build IDs. |
| `verify_inputs` | The exact `inputs` key set is required; record, components, source, and evidence digests are recomputed, and `manifest_sha256` is recomputed from the canonical manifest containing the recomputed build ID and evidence digest. |
| `verify_verdict` | The result descriptor is accepted and its source, LLVM, artifact, and evidence layers passed. |
| `machine_tv` | The accepted descriptor's object and LLVM digests equal both the bundle record and the corresponding member-file digests. |

## Links not established

The verifier emits this fixed list in `links_not_established`; these limits are part of the result, not implied guarantees:

- `execution_log_verdict_not_bound_to_certificate` — the execution-log verdict digest does not include the certificate hash.
- `external_and_bundle_certificate_hashes_differ_join_is_atom_content_hash` — the two certificate files have different top-level hashes; the consumer joins by atom content.
- `build_id_trusted_from_manifest_channel` — this slice receives the expected build ID through the manifest, not an authenticated channel.
- `verify_result_descriptor_unsigned_bound_by_digests_and_replay` — mumei #1600 adds consumed-input digests; this checker recomputes them and requires a matching verification replay, but the descriptor itself remains unsigned.
- `native_bundle_commands_not_in_execution_log` — native build and acceptance commands do not add execution-log entries.
- `machine_tv_descriptor_unsigned_in_this_slice` — the machine-TV descriptor has no producer signature here.
- `audit_evidence_and_bench_not_in_this_slice` — audit evidence and machine-TV benchmark retention are outside this first slice.
- `no_witnessing_or_clock_authenticity` — the execution chain is internally checked but has no external witness or trusted clock.

## Findings from implementation

- The external `verify --proof-cert` certificate and the bundle's `proof-cert.json` have identical per-atom `content_hash`, but different `proof_hash` and `certificate_hash` values; the bundle certificate labels the file `native-source.mm`. The join is atom `content_hash` plus `source_sha256`, not certificate hash. `verify-cert --strict bundle/proof-cert.json chain.mm` passes against the original source.
- The `native-bundle verify` result descriptor (`mumei.bundle-verification-result/v1`) now carries additive `inputs` digests through mumei #1600. This checker recomputes those digests and replays verification using its own canonical manifest, closing the prior input-binding gap for this slice. The descriptor remains unsigned: its verdict and digests can be forged together without the independent replay.
- Correction to #432 seam S4: the `accept-object` descriptor carries `object_sha256` and `llvm_sha256` in addition to `build_id`; it is still unsigned in this slice.
- `native-bundle build` re-verifies the source but appends nothing to the execution log; there is one entry after `verify` plus `build`, confirming S5.
- Appending one byte to `program.o` makes `native-bundle verify` reject with all four layers (source, LLVM, artifact, evidence) failed, not only artifact, because the snapshot digest check fails first.
