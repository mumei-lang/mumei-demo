# Chain-evidence audit-pack and benchmark lane

## Separate multifile link closure fixtures

With a Mumei build that includes
[`native-bundle accept-link`](https://github.com/mumei-lang/mumei/pull/2122), run:

```bash
python3 scripts/run_link_closure_fixtures.py --mumei-bin ../mumei/target/debug/mumei
```

The runner prints the producer's JSON report and exit code for each of
three cases: a fresh multifile build, the same pinned bundle with a changed
live dependency, and a separate build that needs an unprovided effect.
The Chain Evidence workflow checks those fixture outcomes, including that
contract coherence and runtime-region isolation remain `unchecked`.
The runner checks that each report's outcome matches the producer's process
exit code; it does not make an acceptance decision of its own. The runner's
exit code indicates whether collection succeeded, not whether any individual
link was accepted. The build IDs are derived from local fixture builds, not
authenticated external pins.
This lane does not change the v4 chain or its evidence format.

## Audit pack and benchmark

This lane links `chain.mm` through `mumei verify --proof-cert`, a native bundle, the `native-bundle verify` result, and an `accept-object` machine-TV descriptor. It also joins the mumei-agent audit evidence pack through the reviewed `divide` reference atom's content hash and checks one retained machine-TV benchmark case (`GO01-D02`). The consumer recomputes digests and joins from the files; it does not trust the claims in `chain-evidence.json`. The checker requires a mumei `develop` binary with #1600's consumed-input digests and a mumei-agent checkout with its audit dependencies installed.

Run from the repository root with a built mumei develop binary and the agent virtual environment:

```bash
python3 scripts/run_chain_evidence.py \
  --mumei-bin ../mumei/target/debug/mumei \
  --mumei-agent-repo ../mumei-agent \
  --mumei-agent-python ../mumei-agent/.venv/bin/python \
  --output /tmp/chain-real
python3 scripts/verify_chain_evidence.py /tmp/chain-real \
  --mumei-bin ../mumei/target/debug/mumei --json
```

The producer refuses a non-empty output directory. It runs the mumei stages in a temporary work directory and copies only the required artifacts and `audit-pack/` tree into the output, discarding intermediate reports, logs, and caches. It removes the canonical `manifest.json` after `native-bundle verify` consumes it; the checker reconstructs that manifest from the recomputed build ID and evidence digest. The evidence-pack builder writes to a temporary directory, then the producer copies its `evidence-pack/` tree to `audit-pack/` and copies the reviewed contract to `audit-reference.mm`. The producer also runs the benchmark from the repository root, retains its bundles temporarily, and copies the report, source, and only the fixed `GO01-D02` bundle into the evidence directory. Without `--mumei-bin`, the checker performs independent structural checks. Supplying it replays the strict external and bundle certificate checks, `native-bundle verify`, strict audit-reference certificate validation, and `accept-object` against the retained benchmark bundle; the `inputs` object from the native-bundle replay must exactly match the stored one.

The outer closed artifact map contains exactly `chain.mm`, `chain.proof.json`, `execution-log.jsonl`, `bundle/native-bundle.json`, `bundle/proof-cert.json`, `bundle/program.ll`, `bundle/program.o`, `bundle/program`, `evidence.json`, `verify-result.json`, `machine-tv.json`, `audit-reference.mm`, `audit-pack/manifest.json`, `bench/machine_tv_bench.json`, `bench/case.mm`, and the five files under `bench/bundle/` (`native-bundle.json`, `proof-cert.json`, `program.ll`, `program.o`, and `program`). The checker walks the whole output directory, rejecting unexpected files and directories outside `audit-pack/`, as well as symlinks and non-regular files anywhere. The nested manifest hashes the pack's canonical files, and the existing pack verifier enforces its file set and independently validates the execution-chain extra. The outer checker delegates regular files and directories under `audit-pack/` to that verifier; because it validates files rather than empty directories, an otherwise empty extra directory inside the pack is currently accepted.

| Link | Digests or claims equated by the consumer |
|---|---|
| `artifact_digests` | Each required outer artifact digest equals the SHA-256 of its regular file; unexpected files/directories outside `audit-pack/`, symlinks, and non-regular files are rejected. Regular files and directories inside `audit-pack/` are delegated to the pack verifier. |
| `execution_chain` | Recomputed chain head equals `claims.chain_head`; `sha256(chain.mm)` occurs as an execution-log `input_digest`. |
| `certificate_source` | External and bundled certificate `(name, content_hash)` sets equal each other and the bundle record's source atom hashes; claimed certificate hashes equal the files' fields. |
| `bundle_source` | `sha256(chain.mm)` equals both `record.source.source_sha256` and `claims.source_sha256`. |
| `bundle_members` | Record digests for LLVM IR, object, certificate, and executable equal their member-file digests. |
| `build_id` | `sha256(native-bundle.json)` equals the chain claim, `verify-result.inputs.record_sha256`, evidence, and machine-TV build IDs. |
| `verify_inputs` | The exact `inputs` key set is required; record, components, source, and evidence digests are recomputed, and `manifest_sha256` is recomputed from the canonical manifest containing the recomputed build ID and evidence digest. |
| `verify_verdict` | The result descriptor is accepted and its source, LLVM, artifact, and evidence layers passed. |
| `machine_tv` | The accepted descriptor's object and LLVM digests equal both the bundle record and the corresponding member-file digests. |
| `audit_pack` | The nested pack passes the existing closed-world structural verifier; the pack root must not be a symlink. |
| `audit_reference` | The copied contract digest matches the pack's declared reference input and occurs in its valid execution chain; every reference certificate atom pair is a subset of both chain certificates and matches `bundle/native-bundle.json` source atoms. |
| `audit_candidate` | At least one high-priority migration-plan `function_name` matches a reference-certificate atom name. This is a name join only. |
| `bench_row` | The single `GO01-D02` row matches the reviewed corpus metadata, source and port hashes, the reviewed stability pin, and the SHA-256 of the retained bundle record as its fixed `build_id`. |
| `bench_bundle` | Retained bundle member digests match their files, and `record.source.source_sha256` matches `bench/case.mm`. |

## Links not established

The verifier emits this fixed list in `links_not_established`; these limits are part of the result, not implied guarantees:

- `execution_log_verdict_not_bound_to_certificate` — the execution-log verdict digest does not include the certificate hash.
- `external_and_bundle_certificate_hashes_differ_join_is_atom_content_hash` — the two certificate files have different top-level hashes; the consumer joins by atom content.
- `build_id_trusted_from_manifest_channel` — this slice receives the expected build ID through the manifest, not an authenticated channel.
- `verify_result_descriptor_unsigned_bound_by_digests_and_replay` — mumei #1600 adds consumed-input digests; this checker recomputes them and requires a matching verification replay, but the descriptor itself remains unsigned.
- `native_bundle_commands_not_in_execution_log` — native build and acceptance commands do not add execution-log entries.
- `machine_tv_descriptor_unsigned_in_this_slice` — the machine-TV descriptor has no producer signature here.
- `bench_build_id_not_reproducible_checked_against_retained_bundle_only` — native build IDs are not reproducible; this lane checks the benchmark ID only against the retained bundle record, not by rebuilding it.
- `bench_chain_covers_one_retained_case_not_the_full_corpus` — only the reviewed `GO01-D02` fixed variant is retained and checked.
- `bench_case_independent_of_chain_source_joined_by_artifact_map_only` — `bench/case.mm` is a separate source from `chain.mm`; it is not digest-joined to the chain source and is related to the chain only by co-membership in the closed artifact map and replay with the same binary. The benchmark report's self-reported `verifier` identity is not cross-checked against the chain.
- `audit_findings_joined_by_function_name_not_host_semantic_equivalence` — the high-priority audit candidate is joined by function name only; it does not prove host-code semantic equivalence (the S7 limit).
- `audit_pack_carries_no_build_id_joined_by_reference_atom_hash` — the pack has no native build ID; it joins to the chain through the reviewed reference atom's content hash.
- `no_witnessing_or_clock_authenticity` — the execution chain is internally checked but has no external witness or trusted clock.

## Findings from implementation

- The `divide` atom in `chain.mm` is copied verbatim from the audit pack's reviewed `safe_divide.mm` contract. Its content hash joins the pack's `reference.proof.json`, `chain.proof.json`, `bundle/proof-cert.json`, and bundle source record. The audit pack itself carries no build ID.
- Audit findings and migration candidates are not host-code equivalence evidence. The high-priority candidate is connected by `function_name`; only the reviewed `.mm` atom is connected to the chain by content hash.
- The external `verify --proof-cert` certificate and the bundle's `proof-cert.json` have identical per-atom `content_hash`, but different `proof_hash` and `certificate_hash` values; the bundle certificate labels the file `native-source.mm`. The join is atom `content_hash` plus `source_sha256`, not certificate hash. `verify-cert --strict bundle/proof-cert.json chain.mm` passes against the original source.
- The `native-bundle verify` result descriptor (`mumei.bundle-verification-result/v1`) carries additive `inputs` digests through mumei #1600. This checker recomputes those digests and replays verification using its own canonical manifest. The descriptor remains unsigned: its verdict and digests can be forged together without the independent replay.
- The `accept-object` descriptor carries `object_sha256` and `llvm_sha256` in addition to `build_id`; it is still unsigned in this slice.
- `native-bundle build` is not reproducible: `program.ll` embeds a random `.mumei-native-*` temporary path in its ModuleID, the proof certificate contains a timestamp, and `link_build.arguments_sha256` covers raw arguments. The benchmark's build ID is therefore checkable only against the retained bundle record, not a fresh rebuild; Lane 3b retains one fixed `GO01-D02` case.
- The checker reads `GO01-D02` from the repository contract corpus and its expected outcomes from `scripts/machine_tv_stability_pins.json`. These corpus and pin files are reviewed repository inputs, not producer claims.
- `native-bundle build` re-verifies the source but appends nothing to the execution log; there is one entry after `verify` plus `build`.
- Appending one byte to `program.o` makes `native-bundle verify` reject with all four layers (source, LLVM, artifact, evidence) failed, not only artifact, because the snapshot digest check fails first.
