# Feasibility: input digests in the `native-bundle verify` result

Date: 2026-11-30. Scope: an investigation only, with no implementation. It covers seam (a) from
[chain-evidence/README.md](../../chain-evidence/README.md): the
`mumei.bundle-verification-result/v1` descriptor names no input, so a saved
result on its own cannot say which bytes it judged. mumei at `develop`
`bea4deb1` was read.

## Current state (mumei `src/commands/native_bundle.rs`)

- `verify_bundle` emits `schema_version`, `verdict`, `layers`,
  `checks_performed` and `checks_not_performed`. It carries no build ID, no
  source digest and no evidence/trust digest.
- Since mumei#1558, `read_verify_inputs` reads every input once into
  `VerifyInputs`, and `evaluate_verify` judges only those bytes:
  - `snapshot: Result<SnapshotInputs>`. This holds `record` (`native-bundle.json`
    bytes), `files` (`program.ll`, `program.o`, `proof-cert.json`, `program`)
    and `source` (`Text(String)`, which is the raw bytes after a UTF-8 check,
    or multifile `members`).
  - `evidence: Option<Result<Vec<u8>>>`.
  - `signature.subject` and `signature.trust` (`SignatureInputBytes`: envelope,
    key registry, registry signature, revocation list and revocation signature).
- `verify_bundle` also holds the manifest bytes it parsed.

So every byte the verdict depends on is already in memory at one point:
after `read_verify_inputs` and before `evaluate_verify` takes `inputs` by value.

## Feasibility: yes. It is an output-only change of moderate size.

Digests can be computed from `&inputs` before evaluation and added to the
descriptor. This adds no new verification logic and changes no verdict. A
possible shape:

```json
"inputs": {
  "manifest": {"sha256": "..."},
  "record":   {"path": "bundle/native-bundle.json", "sha256": "..."},
  "components": {"program.ll": "...", "program.o": "...", "proof-cert.json": "...", "program": "..."},
  "source":   {"path": "chain.mm", "sha256": "..."},
  "evidence": {"path": "evidence.json", "sha256": "..."},
  "signature": {"envelope": "...", "subject": "...", "key_registry": "...", ...}
}
```

- `record.sha256` is the observed build ID: the digest of the record bytes
  that were judged, not the manifest's `expected_build_id` echoed back.
- Precedent: `mumei.native-evidence-acceptance/v1` already emits
  `evidence_fingerprint`, the SHA-256 of the record bytes it accepted.
  DESIGN_OBJECT_ACCEPTANCE (f) calls this an attempt binding, which does not
  make the descriptor authentic.
- Compatibility: this is an additive v1 key, as with mumei#1560's manifest
  pins. The only consumer found is mumei-demo's
  `verify_chain_evidence.py`, which reads only `schema_version`, `verdict`
  and `layers`. No mumei-agent consumer was found.
- Size estimate: about 60–100 lines in `native_bundle.rs`, plus
  `test_native_bundle.rs` cases and docs (`CLI_REFERENCE`,
  `analysis-verify-bundle-snapshot.md`, whose "next step" is exactly this).

## Decisions needed before implementation

1. **Read failures.** When an input could not be read, or a pin mismatched,
   should its entry be `null`, be omitted, or carry the error label? Rejected
   verdicts are still emitted today.
2. **Pinned versus observed.** Should a manifest pin be echoed next to the
   observed digest? The recommendation is observed only: the manifest digest
   already binds the pins.
3. **Multifile bundles.** Emit one digest per `sources/` member, or one
   canonical digest over the member map?
4. **Paths.** Emit them as the manifest wrote them (relative), or omit them
   and key the entries by role only?
5. **Text mode.** Change only the JSON output, or the text output too?

## What it does and does not close

- It closes "the result does not name its inputs". A consumer can join
  `verify-result.json` to bundle, source and evidence digests directly, and
  the demo's manifest-closure workaround becomes defence in depth.
- It does not make the descriptor authentic. The descriptor stays unsigned,
  so a holder can still forge both the verdict and the digests together. Only
  re-running `native-bundle verify` closes that (the demo already does this),
  as would a descriptor signature, which is a separate step.
- It does not freeze the directory. Unpinned inputs still have the
  read-timing limit from mumei#1558. The digests say what was read, not that
  it stayed unchanged.
