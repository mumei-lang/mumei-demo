# End-to-end chain evidence: link inventory, seams and demonstration design

2026-11-30. Docs-only scoping for the post-v0.7.2 roadmap item "end-to-end chain evidence": show in one pipeline that verification evidence links without tampering from `mumei verify` certificate → native bundle → machine-TV → mumei-agent audit evidence → mumei-demo bench/CI. Nothing is implemented here; implementation waits for approval. Release-tag-dependent steps (pilot pin upgrade, `mumei-version` bump) are out of scope and marked as such.

Code references are to `mumei` develop, `mumei-agent` develop and `mumei-demo` main as of this date.

## 1. Artifact inventory and the keys that link them

| # | Artifact | Schema / file | Identity it carries | What pins it |
|---|---|---|---|---|
| A | Execution log entry | `mumei.execution-log-entry/v1` (`.mumei/execution-log.jsonl`, `mumei-core/src/execution_log.rs`) | `input_digest` = sha256(verified `.mm` bytes); `verdict_digest` = sha256(`[exit_code, verified, failed, unverifiable, skipped, escalated]`); `verifier_build` = `mumei <ver>+policy<N>`; `chain_digest` over all fields incl. `prev_chain_digest` | Chain linkage; consumer head pin (`execution-chain-head.json`, ledger) |
| B | Proof certificate | `.proof-cert.json` / `reference.proof.json` (`docs/PROOF_CERTIFICATE.md`) | per-atom `content_hash`, `proof_hash`, `dependency_hashes`; top-level `certificate_hash` | `mumei verify-cert --strict` re-derives `certificate_hash` and atom freshness against the source |
| C | Native bundle record | `native-bundle.json` (`NativeBundleRecord`, `mumei-core/src/native_bundle.rs`) | `source.source_sha256`, `specification_sha256`, `implementation_sha256`, `atom_content_hash`, HIR/MIR/translator-IR digests; `files` = sha256 of `program.ll`, `program.o`, `proof-cert.json`, `program` | **build_id** = sha256(`native-bundle.json` bytes), supplied out-of-band as `--expected-build-id` |
| D | Native consumer evidence | `native-bundle recheck-evidence` report (`src/commands/native_bundle/evidence.rs`) | `build_id`; per-record `subject.sha256` (executable, `native-source.mm`, `program.ll`) and `specification` identities from C | `build_id` pin + fresh source/LLVM recheck |
| E | Machine-TV descriptor | `mumei.machine-code-tv/v1` (`recheck-machine-tv --json`) and `mumei.native-evidence-acceptance/v1` (`accept-object`) | `build_id` only (members reached through C) | `build_id` pin |
| F | Composed verify descriptor | `native-bundle verify` (`mumei.bundle-verification/v1` manifest → result) | `expected_build_id`; optional `evidence_sha256` and trust-input sha256 pins (#1560) | manifest pins + producer signature/key registry/revocation |
| G | Audit evidence artifact | `mumei-agent audit` JSON/SARIF, `mumei.migration-execution/v1`, audit action artifact | source path/sha256, generated `.mm` sha256, proof-certificate path/hash; audit action stages `.mumei/execution-log.jsonl` (mumei-agent#1448) and bundles an independent chain checker (#1449) | SARIF fingerprints (`mumeiAuditFinding/v1`); chain checker |
| H | CI evidence pack | `mumei-demo.ci-evidence-pack/v2` (`scripts/build_ci_evidence_pack.py`) | `manifest.json` sha256 of every artifact; `execution-log.jsonl` + `execution-chain-head.json` | `verify_ci_evidence_pack.py` hash check, chain stage, optional `verify-cert --strict` |
| I | Machine-TV bench report | `mumei-demo.machine-tv-bench/v1` (`scripts/run_machine_tv_bench.py`) | per case `source_hash`, `port_hashes`, `build_id`; `verifier`, `toolchain`, `demo` git identity | `check_machine_tv_stability.py` exact-tuple pins (`machine_tv_stability_pins.json`) |
| J | Execution-chain lane | `execution-chain-lane/{execution-log,ledger}.jsonl` (`execution-chain-lane.yml`) | chain head, `mumei-demo.chain-head-publication/v1` ledger entries | continuity check against committed ledger |

**The shared join key is sha256 of the source bytes.** It appears as A.`input_digest`, C.`source.source_sha256`, D.`subject.sha256` of `native-source.mm`, G source sha256 and I.`source_hash`. The second key is **build_id**, which connects C → D/E/F/I. The third is **certificate content**: C pins `proof-cert.json` by sha256 and B's `content_hash` ties atoms to source. Every link in the chain can therefore be expressed as an equality between digests the consumer recomputes itself.

## 2. Seams: where the chain is broken or unverified

| # | Seam | Status | Why it matters |
|---|---|---|---|
| S1 | Execution log ↔ certificate | **Not linked.** `verdict_digest` hashes only the exit code and outcome counts; it does not commit to `certificate_hash` or the verify report. | A log entry proves "this source was verified with these counts", not "this certificate was produced". Two different certificates for the same source and counts are indistinguishable from the log. |
| S2 | Certificate (`verify --proof-cert`) ↔ bundle `proof-cert.json` | **Not linked.** `native-bundle build` re-verifies and generates its own certificate; nothing compares it to an externally produced certificate. | The demo must either use the bundle's certificate as the canonical one or add a consumer-side equality check on source sha256 / atom `content_hash`. |
| S3 | build_id distribution | **Out-of-band by design.** Every native layer trusts the caller's `--expected-build-id`. | The chain is only as strong as the channel that delivers build_id. Nothing in A, G or H records it today. |
| S4 | Machine-TV descriptor ↔ evidence | **Identity only.** E carries `build_id`, no digest of the object it evaluated beyond what C pins, and is not signed. | Fine for a fresh recheck; a *saved* descriptor is producer self-testimony unless replayed (`recheck-object-acceptance` + signature). |
| S5 | Native layers ↔ execution log | **Not logged.** Only `mumei verify` appends to the execution log; `native-bundle build/verify/recheck-*` do not. | The chain records source verification history but not native build/acceptance history. |
| S6 | Audit evidence ↔ native bundle / machine-TV | **No link.** The audit pack (H) carries audit JSON, SARIF, migration execution, a reference certificate and the execution log, but no bundle, build_id or machine-TV descriptor. | The audit lane and the native lane run on different inputs; there is no artifact today that spans both. |
| S7 | Audit host code ↔ generated `.mm` | **Not a semantic link by design.** Migration execution and body ports are explicitly not host semantic-equivalence proof (`AUDIT_CONTRACT.md`). | The chain claim must start at the `.mm` the audit emits, not at the host code. |
| S8 | Bench report ↔ evidence | **Checked against one retained bundle, not reproducible.** `GO01-D02`'s fixed row is checked against the reviewed corpus, stability pin, source and retained bundle record. | Native build IDs are not reproducible: `program.ll` embeds a random `.mumei-native-*` temporary ModuleID path, the proof certificate includes a timestamp, and `link_build.arguments_sha256` covers raw arguments. Lane 3b retains one case so its build ID can be checked against the retained bundle, not a rebuild. |
| S9 | Verifier identity | **Weak.** `verifier_build` and certificate `mumei_version` are self-reported; pre-release develop binaries report `0.7.1` (release-preparation pack, friction finding 2). | Cross-checking verifier identity across A/B/E is a consistency check, not an authenticity check. |
| S10 | Witnessing / clock | **Known Phase A limit.** Wholesale regenerated history and `declared_at` are unwitnessed (`2026-11-30-execution-chain-phase-a-value.md`, `CLOCK_AUTHENTICITY_POLICY.md`). | Out of scope here; the demo must say so rather than imply forgery resistance. |
| S11 | Pilot consumer | **Tag-dependent.** The pilot's v0.7.1 pin predates the execution log (release-preparation pack §1). | Excluded from this scoping per the parent's instruction. |

Already closed (no work needed): bundle member substitution (C pins every member; #1525/#1536/#1550/#1558 thread one snapshot through `native-bundle verify`), evidence/trust input substitution when pinned (#1560), chain truncation/rollback when the head is pinned (mumei-demo#404), execution-log tampering inside the chain (7/7 tamper classes detected).

## 3. Demonstration design

One fixture-safe pipeline, run in CI from a single `.mm` source, that ends in one **chain manifest** the consumer verifies with independent code. No new upstream verification logic is required for Lanes 1–4; Lane 5 lists the upstream changes that would close the remaining seams.

### Lane 1 — source verification (mumei verify)

- Input: a pure-i64 `.mm` that is inside the native and machine-TV profile (e.g. the existing `lane_probe` shape or a positive-control case from `machine_tv_stability_pins.json`).
- Run `mumei verify --json --proof-cert` in a fresh workspace.
- Record: `source_sha256`, `certificate_hash`, the new execution-log entry and chain head.
- Consumer checks: `verify-cert --strict`; `check_execution_chain.py --input <source>` (membership).

### Lane 2 — native bundle and machine-TV

- `native-bundle build` on the same source; compute `build_id` = sha256(`native-bundle.json`).
- `native-bundle verify` with a manifest that pins `expected_build_id` and `evidence_sha256`; `accept-object --json` for the machine-TV verdict.
- Consumer checks: `record.source.source_sha256 == Lane 1 source_sha256` (closes S2 on the consumer side); `machine-code-tv.build_id == build_id`; descriptor `checks_not_performed` is carried verbatim.

### Lane 3 — audit evidence

- Lane 3a reuses the existing deterministic audit pack unchanged and copies its reviewed `safe_divide.mm` contract into chain-evidence. Its `divide` atom joins the pack certificate to the chain and bundle certificates by content hash; the high-priority migration candidate joins by function name only.
- The chain-evidence consumer runs `verify_ci_evidence_pack.py` structurally and, with a mumei binary, strictly revalidates the reference certificate.
- The claim stops at the reviewed `.mm`; it does not establish host-code semantic equivalence (S7).

### Lane 4 — chain manifest and consumer verifier (mumei-demo)

- The `mumei-demo.chain-evidence/v4` artifact lists each link as an equality the consumer recomputes:
  - `source_sha256` (A.input_digest = B atoms' source = C.source.source_sha256)
  - the reviewed reference atom's `content_hash` (H reference certificate = B chain certificate = C bundle certificate and source atom)
  - `certificate_hash` (B) and `files["proof-cert.json"].sha256` (C)
  - `build_id` (C = D = E = F)
  - execution-chain head (A, pinned as in H)
  - bench row for the same `source_hash`/`build_id` when the case is in the bench corpus (I)
- `scripts/verify_chain_evidence.py` recomputes every digest from the artifacts, fails closed on mismatches, and emits the remaining limits as `links_not_established`, mirroring the `checks_not_performed` vocabulary.
- Tamper matrix tests cover certificate/reference-atom substitution, `program.o`, source, execution-log truncation, `build_id`, machine-TV descriptor substitution, and the audit candidate link.

### Lane 5 — upstream changes that would close seams (each a separate proposal)

| Seam | Proposal | Repo |
|---|---|---|
| S1 | Add `certificate_hash` (when `--proof-cert` is set) to the execution-log verdict payload, as a new schema version | mumei |
| S5 | Append execution-log entries from `native-bundle build` and `native-bundle verify` (input = build_id, verdict = descriptor digest) | mumei |
| S3/S4 | Emit consumed-input digests in the `native-bundle verify` descriptor (the long-term item from `analysis-verify-bundle-snapshot.md`) | mumei |
| S6 | Carry `build_id` and the machine-TV descriptor in the audit evidence pack as an optional role | mumei-agent / mumei-demo |
| S8 | Retain per-case bundle manifests and descriptors as a bench artifact | mumei-demo |

### Placement and cost

- Run Lanes 1–4 as a new `chain-evidence` job in mumei-demo, triggered on `workflow_dispatch`, weekly, and on changes to its own scripts, sharing the cargo cache key with `execution-chain-lane.yml` (the mumei build dominates cost; the chain checks are milliseconds).
- Fixture-safe: no LLM calls (Lane 3 uses the deterministic reference-contract path), no network beyond checkout.
- Tag-independent: all steps use mumei/mumei-agent develop. The pilot upgrade (S11) is a follow-up after the release.

### What the demo will and will not claim

- Will claim: every artifact in the pipeline refers to the same source bytes, certificate and build, and any substitution of one artifact is detected by a consumer that recomputes digests independently.
- Will not claim: host-code semantic equivalence (S7), witnessed time or forgery resistance against a producer that regenerates every artifact (S10), or verifier authenticity (S9).

## 4. Suggested order

1. Lane 4 skeleton with Lanes 1–2 (mumei-demo only, no upstream change).
2. Add Lane 3 using the existing evidence-pack path.
3. Upstream S1 and S5 proposals, then extend the chain manifest.
4. After the release: pilot pin upgrade and the same manifest in the pilot (S11).
