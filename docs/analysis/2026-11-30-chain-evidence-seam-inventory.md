# Chain evidence: final seam inventory after Lane 3

2026-11-30. Docs-only. This updates the seam list in [`2026-11-30-end-to-end-chain-evidence-scoping.md`](2026-11-30-end-to-end-chain-evidence-scoping.md) (#432) after the work that followed it:

| PR | Change |
|---|---|
| mumei#1600 | `native-bundle verify --json` emits the consumed-input digests (`inputs`) |
| mumei-demo#434 | Minimal certificate → bundle → verify → machine-TV chain with an independent checker |
| mumei-demo#437 | Checker consumes `inputs`; the retained manifest workaround is removed |
| mumei-demo#438 | Lane 3a: mumei-agent audit evidence pack joined through the reviewed `divide` atom |
| mumei-demo#439 | Closed directory world for the evidence directory |
| mumei-demo#440 | Lane 3b: one retained machine-TV bench bundle checked against its `build_id` |

The current checker (`scripts/verify_chain_evidence.py`, schema `mumei-demo.chain-evidence-check/v4`) recomputes 14 links and runs 5 replays. Its fixed `links_not_established` list is the machine-readable form of the remaining seams below. Tag-dependent work (pilot pin, release identity) stays out of scope.

## 1. Rating scales

**Severity** (verification-native: what a consumer can be made to accept):

- **High**: a producer that regenerates artifacts consistently can make the consumer accept a claim that is false, and no replay in the pipeline detects it.
- **Medium**: the link holds only through an independent replay, a reviewed repository input, or co-location in the closed artifact map, not through a digest that one artifact commits to. A consumer that skips the replay or reads one artifact on its own is not protected.
- **Low**: coverage, scope or diagnostic limit. The chain still fails closed.

**Priority**:

- **P1**: do next. Upstream-only, bounded, and closes or unblocks other seams.
- **P2**: needs a design decision first (signing, publication, witnessing) or depends on a P1 item.
- **P3**: opportunistic, scope extension, or research.

## 2. Closed seams

| Seam (#432 id) | Closed by | How the consumer checks it now | Residual (tracked below) |
|---|---|---|---|
| Bundle member substitution and cross-layer re-reads | mumei#1525, #1536, #1550, #1558 (before #432) | `native-bundle verify` evaluates one in-memory snapshot; the checker recomputes every member digest (`bundle_members`) | — |
| Evidence / trust input substitution | mumei#1560 (before #432) | manifest pins `evidence_sha256` and trust-input digests | — |
| S2 external certificate ↔ bundle certificate | #434 | `certificate_source`: per-atom `(name, content_hash)` and `source_sha256` match across `chain.proof.json`, `bundle/proof-cert.json` and the bundle record; both certificates pass `verify-cert --strict` on replay | Top-level `certificate_hash` still differs (fact, not a gap; R1 depends on it) |
| Verify result not tied to its inputs (found in #434) | mumei#1600, #437 | `verify_inputs`: the exact `inputs` key set, and record/component/source/evidence/manifest digests recomputed from the files; the replay's `inputs` must equal the stored ones | The descriptor is unsigned (R4) |
| S6 audit evidence ↔ native bundle | #438 | `audit_pack`, `audit_reference`: the reviewed `divide` atom's `content_hash` is identical in the pack reference certificate, both chain certificates and the bundle source record; the reference digest appears in the pack's execution log | No build_id in the pack; host code joined by name (R7) |
| Extra files in the evidence directory (found in #437) | #439 | `artifact_digests` walks the directory and rejects unexpected files, directories, symlinks and non-regular entries outside `audit-pack/`; the producer no longer leaves intermediates | Empty directories inside `audit-pack/` (R10) |
| S8 bench report ↔ evidence | #440 (partial) | `bench_row`, `bench_bundle`, replay `bench_accept_object`: the `GO01-D02` row matches the reviewed corpus and stability pin, its fixed `build_id` equals sha256 of the retained record, and `accept-object` accepts the retained bundle | Builds are not reproducible (R5); one independent case (R6) |

## 3. Remaining seams

| # | Seam | `links_not_established` id | Severity | What closing it depends on | Priority |
|---|---|---|---|---|---|
| R1 | S1: execution-log `verdict_digest` hashes the exit code and counts only, not `certificate_hash`. Two certificates for the same source and counts are indistinguishable in the log. | `execution_log_verdict_not_bound_to_certificate` | Medium (the checker compensates with the strict certificate replay) | Upstream mumei: a new execution-log entry schema version whose verdict payload includes `certificate_hash` when `--proof-cert` is set. The checker would then join log → certificate directly. | **P1** |
| R2 | S5: `native-bundle build/verify/accept-object` add no execution-log entries, so native build and acceptance history is outside the chain. | `native_bundle_commands_not_in_execution_log` | Medium | Upstream mumei: append entries with input = build_id and verdict = descriptor digest. Design together with R1 (same schema bump). Gives R3 a logged home for build_id. | **P1** (with R1) |
| R3 | S3: the expected build_id reaches every native layer through the manifest, not an authenticated channel. The checker recomputes it from the record, so the chain is internally consistent, but a consistent substitution of record + manifest + descriptors is detected only by replay. | `build_id_trusted_from_manifest_channel` | Medium | R2 (log the build_id) plus an authenticated publication of the log head (R9), or a producer signature over the build_id. | P2 |
| R4 | Unsigned descriptors: the `native-bundle verify` result and the `accept-object` machine-TV descriptor can be forged together with their digests. Only the replays in the checker detect it. | `verify_result_descriptor_unsigned_bound_by_digests_and_replay`, `machine_tv_descriptor_unsigned_in_this_slice` | Medium | A descriptor-signing design reusing the existing producer-signature / key-registry / revocation inputs (`KEY_ROTATION.md`); alternatively R2 (descriptor digest in the log) plus R9. | P2 |
| R5 | `native-bundle build` is not reproducible: the `program.ll` ModuleID embeds a random `.mumei-native-*` absolute temp path, the bundle `proof-cert.json` carries a `timestamp`, and `link_build.arguments_sha256` hashes raw arguments. A build_id can only be checked against a retained bundle, never by rebuilding. | `bench_build_id_not_reproducible_checked_against_retained_bundle_only` | Medium (no independent rebuild check exists for any build_id) | Upstream mumei determinism; feasibility study runs in a separate lane. The certificate timestamp needs a decision (exclude from the bundle certificate, or fix it to a declared value), and changing the bytes changes every build_id, so existing pins must be re-derived. | **P1** (unblocks rebuild verification, R6 and a stronger R3) |
| R6 | The bench part of the chain is one retained case (`GO01-D02` fixed) out of 71, and its source is independent of `chain.mm`: it shares no digest with the chain and is joined by co-membership in the closed artifact map and replay with the same binary. The bench report's self-reported `verifier` is not cross-checked. | `bench_chain_covers_one_retained_case_not_the_full_corpus`, `bench_case_independent_of_chain_source_joined_by_artifact_map_only` | Low (scope of the demo chain) | Either retain all bench bundles (artifact size and CI time), or rebuild-check them once R5 lands. Cross-checking `verifier` is a consistency check only until R8. | P3 |
| R7 | Audit residuals: the audit pack carries no build_id and joins through the reviewed atom's `content_hash`; audit findings and migration candidates join the contract by function name only (S7). | `audit_pack_carries_no_build_id_joined_by_reference_atom_hash`, `audit_findings_joined_by_function_name_not_host_semantic_equivalence` | Low for the build_id join (the atom hash is a content join). The S7 limit is by design: no digest can close host-code ↔ `.mm` semantic equivalence. | build_id: an optional bundle role in the pack (mumei-agent / mumei-demo). S7: semantic-equivalence research, outside this chain. | P3 (build_id); research (S7) |
| R8 | S9: `verifier_build` and certificate `mumei_version` are self-reported; develop binaries report `0.7.1`. | (not in the list; consistency only) | Medium for release claims | Release build provenance (tag-dependent, excluded here). | P2, after the release |
| R9 | S10: no external witness or trusted clock. A producer that regenerates the whole history consistently is not detected. | `no_witnessing_or_clock_authenticity` | **High** under the adversarial-producer model (the one seam where no replay helps); accepted Phase A limit | Witnessing design: publication of chain heads to an external, append-only log and a clock-authenticity policy (`CLOCK_AUTHENTICITY_POLICY.md`). | P2 (largest design item) |
| R10 | An empty extra directory inside `audit-pack/` is accepted, because the pack verifier checks files, not directories (found in #439). | (README only) | Low (no bytes can be smuggled) | mumei-demo only: `verify_ci_evidence_pack.py` rejects directories that are not ancestors of manifest files. | P3 (cheap) |
| R11 | Appending one byte to `program.o` fails all four verify layers, not only the artifact layer, because the snapshot digest check fails first. Fails closed but does not localise the fault. | (README only) | Low (diagnostic) | Upstream mumei diagnostics: report the snapshot mismatch as artifact-layer first. | P3 |
| — | S11: the pilot consumer's pin predates the execution log. | — | — | Tag-dependent; excluded. | after release |

## 4. Recommended order

1. **R1 + R2** in one upstream mumei proposal (execution-log schema bump: certificate_hash in the verdict, native-bundle entries). Then extend the chain checker to join log → certificate and log → build_id directly.
2. **R5** upstream determinism, after its feasibility study. Then add a rebuild check for the chain bundle and the bench case.
3. **R3 / R4 / R9** as one signing-and-witnessing design, because they share the answer to "who vouches for a descriptor or a head".
4. **R8** after the release.
5. **R6, R7 (build_id), R10, R11** opportunistically. R10 is a small mumei-demo change.

## 5. What release notes can claim

- Can claim: one CI pipeline (`chain-evidence.yml`) links a `mumei verify` certificate, the native bundle, `native-bundle verify` with consumed-input digests, the machine-TV acceptance, the mumei-agent audit evidence pack and one machine-TV bench case. An independent checker recomputes every link from the files in a closed directory, and replays certificate checks, `native-bundle verify` and `accept-object`. Substituting or adding any artifact is detected (tamper matrix in `tests/test_verify_chain_evidence.py` and in CI).
- Must not claim: forgery resistance against a producer that regenerates everything (R9), authenticated descriptors or build_id delivery (R3, R4), reproducible native builds (R5), verifier authenticity (R8), or host-code semantic equivalence (R7/S7).
