# Payment/ledger audit starter

This directory is a repo-root-shaped starter for the first existing-code audit gate. Copy its contents into a throwaway consumer repository root, preserving the `.github` directory, then open a pull request. From a `mumei-demo` checkout, one copy command is:

```bash
cp -a templates/payment-ledger-starter/. /path/to/consumer-repo/
```

The `.github` directory is hidden by default in many file browsers and shell listings; confirm that `.github/workflows/mumei-audit.yml` exists in the consumer repository before opening the pull request. The included workflow audits a small stdlib-only Python payment/ledger fixture, uploads the evidence artifact, downloads that artifact in a separate job, and verifies the downloaded artifact without re-running proof certificates.

The starter also carries a separate optional post-adoption example under `.github/workflows/mumei-post-adoption.yml`, `.mumei/migration-adoption.json`, and `mumei/payment/split_cents.mm`. **This example is not proof that the host Python implementation is semantically equivalent to the `.mm` specification.** It shows how to operate a human-reviewed `.mm` as a trusted repository input after migration review; it does not turn a blocked generated artifact into an approved migration.

This README is the minimal starter runbook. The [GitHub Actions CI reference](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md) is the canonical detailed reference for artifact entries, step outputs, baseline operation, migration states, and evidence boundaries.

For the first real consumer pilot, follow the [fresh consumer pilot runbook](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md#fresh-consumer-pilot-runbook): use a dedicated private throwaway repository, push the starter to `main`, then open a pull request from a pilot branch because the workflow does not run on the initial `main` push alone.

## Ten-minute path

A maintainer can reach **evidence generation and review-handoff confirmation** in about ten minutes on a small repository. That does not mean the human migration review is complete in ten minutes; reviewing the candidate contract and deciding whether to migrate remains human work. The first uncached run can also take longer while Python, uv dependencies, and the mumei installer are populated.

This is a GitHub Actions CI-first path. The composite action provisions Python, uv, and the mumei toolchain on the runner; the consumer workstation does not need Rust, Z3, LLVM, or sibling `mumei` repositories. `make setup` in `mumei-demo` is maintainer setup for developing that repository, not a consumer prerequisite, and full local reproduction of composite-action artifact semantics is outside this ten-minute path.

Expected fixture-smoke result:

- the first audit run exits `1`: the fixture's intentional unguarded `split_cents` floor division (`amount_cents // recipient_count`) is one logical division defect, surfaced as one high-confidence finding row — the violation row with its `recipient_count=0` counterexample values embedded inline — alongside the spec-precondition row. That exit 1 is the detection positive control — the audit working correctly — not an action or template defect. The documented baseline-adoption flow below is the management response, and after the reviewed finding is adopted into `audit-baseline.json` the audit exits `0`;
- one high-priority migration hint names `split_cents`;
- one migration execution candidate named `split_cents` is in `blocked` state;
- `review_required` is `true`;
- the strict downloaded-artifact verification job passes.

`blocked` is retained review evidence, not an operational failure of the action.

The starter passes `--fail-on high-confidence`. A passing audit means only that no non-suppressed high-confidence code evidence failed the gate; it does not mean that there are no findings, no model limitations, or proof success. Audit exit `1` is finding-policy failure after a completed audit, while exit `2` is operational or extraction failure. See the [baseline and fail-on reference](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md#baseline-and-fail-on-operation) before tuning the gate.

The downloaded-artifact verification job is positive-path fixture smoke. It runs even when the audit job fails, because artifact integrity is independent of the audit verdict: the action uploads evidence with `if: always()` on audit exit 1/2 as well, a missing or partial artifact fails closed at the download step, and only a cancelled audit job skips verification. A passing verification job means artifact integrity only, never that the audit itself passed; the audit verdict is the audit job's own result.

## Required inputs and permissions

The starter pins the composite action to commit `e9cae9ae4f00a9b6148bf13923f382add295361e`. That is the only manual pin: the artifact verifier script revision is derived at runtime from the action's own `evidence_verifier_ref` output, so accidental skew from independently manual action/verifier pins is removed. This is operational consistency assistance, not a trust anchor: a compromised, misreferenced, or buggy action could report a wrong revision, and the artifact verifier's own fail-closed checks remain the integrity boundary. The derivation fails closed when the action does not run from an immutable 40-hex commit, so keep the `uses:` pin a full commit SHA rather than a branch or tag.

The audit job uses `contents: read` plus `security-events: write` for the SARIF upload. The verification job adds `actions: read` so it can download the artifact. `upload-sarif` is `true`: SARIF uploads to GitHub code scanning as an information lane that never gates, validated end to end in the consumer pilot. Private repositories need GitHub Advanced Security for code scanning; there set `upload-sarif: false` and remove the permission. The audit job permissions block keeps checkout access while adding code-scanning access:

```yaml
permissions:
  contents: read
  security-events: write
```

The SARIF file is already present in the evidence artifact either way.

No LLM secret is required. The workflow explicitly sets `LLM_API_KEY` and `OPENAI_API_KEY` to empty strings for the action step so repository- or organization-level secrets do not silently change the adoption gate into an LLM-backed audit. Do not pass secret values through action inputs.

`migration_execution.json` is a fresh workspace-local `.json` output on each run. Do not commit or cache `.mumei-audit/` outputs.

## Applying it to real source

The fixture smoke is intentionally narrow. After it proves the path in a throwaway repository:

1. Delete `src/payment_ledger.py` or replace it with the repository's own payment/ledger code.
2. Point `code-file` at that source tree and adjust `language` if needed.
3. Delete the one marked block beginning `BEGIN payment fixture smoke positive control` and ending `END payment fixture smoke positive control`. That single removable step contains both the positive candidate-control invocation and the exact `split_cents` handoff assertion; the preceding `Verify downloaded artifact integrity` step remains generic artifact verification and keeps `--require-hidden-companion`.
4. Decide the zero-candidate policy explicitly. The generic verifier fails closed on zero candidates by default even after the fixture-smoke block is deleted. If zero candidates are acceptable for real source, add `--allow-zero-candidates` to the generic verification step while keeping `--require-hidden-companion`; this preserves artifact envelope, zero-count, schema, boundary, provenance, companion, hidden-file, and configured forbidden-literal validation. An empty candidate list has no generated `.mm` candidate claims, while nonzero candidate claims remain path/hash validated. Do not interpret zero candidates as proof failure or proof success. If migration candidates are required, omit `--allow-zero-candidates` and add a repository-specific positive-candidate assertion instead of reusing the payment fixture assertion.
5. Keep `migration-execution-output` enabled when migration evidence is wanted. Candidate-level `operational_error` fails the composite action as consumer policy; `blocked` and `ready_for_human_review` remain review evidence and do not independently fail CI.

## Baseline and review handoff

`audit-baseline.json` is input policy in `mumei.audit-baseline/v1` format. The starter begins with an empty fingerprint list. `--write-baseline` refreshes `.mumei-audit/generated-baseline.json` in the runner workspace on every run; it does not update the committed input baseline automatically. In the downloaded evidence artifact, review the root `generated-baseline.json` entry. Only after a human accepts those suppressions as repository policy, copy that reviewed content into `audit-baseline.json` and commit it. Baseline suppression is CI policy, not evidence, and should receive explicit human review; protecting it with CODEOWNERS is recommended for production adoption.

Before reviewing candidates, read [`migration-recommendation-gate.json`](migration-recommendation-gate.json): the current recommendation tier (`T-alloc`/`T-caution`/`T-manual`) derived from mumei-demo measurement rounds. The tier is a recommendation taxonomy only — never correctness, approval, or semantic-equivalence evidence — and no tier relaxes the mandatory human review below.

Review `migration-execution/migration_execution.json`, `migration-execution/status.json`, and copied files under `migration-execution/generated-artifacts/` before acting on a migration candidate. Paths embedded inside `migration_execution.json` are runner/workspace provenance, not portable links in the downloaded artifact; use the copied companion files instead. Treat `ready_for_human_review` as a review queue, not permission to merge generated code. Treat `blocked` as retained evidence gaps for a human. Follow [`MIGRATION_REVIEW.md`](MIGRATION_REVIEW.md) for the ordered path from artifact review to an adopted repository-owned `.mm`, manifest update, and optional post-adoption verification. Use [`TRIAGE.md`](TRIAGE.md) when the audit or artifact-verification lane turns red.

For the payment fixture, review at least:

- whether `recipient_count > 0` must become an explicit precondition or runtime validation for payout splitting;
- the integer-split remainder policy in `payout_summary`;
- account-existence, negative-amount, and non-negative-balance requirements in `transfer_cents`.

## Optional post-adoption verification example

The audit workflow above stops at migration evidence and review handoff. The separate `mumei-post-adoption.yml` workflow is intentionally not part of that evidence-generation path. It demonstrates the next operational stage: a reviewer has inspected the blocked migration candidate, rewritten or accepted the contract as a repository-owned specification, and adopted `mumei/payment/split_cents.mm` as trusted input.

The example `.mm` is not the blocked generated artifact copied through as a pass. It is a small reviewed input with explicit preconditions and integer-split bounds. The workflow performs two checks:

1. fresh `mumei verify` of the adopted `.mm` with a pinned mumei toolchain;
2. a host-source drift check comparing `src/payment_ledger.py` with the hash recorded in `.mumei/migration-adoption.json`.

`.mumei/migration-adoption.json` uses the explicitly repo-local schema name `example.consumer-migration-adoption/v0`; it is a template example, not a product schema or stable API. It records the host path/hash, function name, generated `.mm` hash as provenance, review decision, blocker resolution, and adopted `.mm` path/hash. In this example the generated hash intentionally differs from the adopted hash because the reviewer strengthened the weak blocked draft; the hash relationship is provenance, not semantic-equivalence evidence. Treat it as reviewer-owned policy metadata and protect it with CODEOWNERS in production.

Certificates are not committed by default in this template. Fresh verification is the primary correctness lane. If a repository deliberately adopts certificate distribution, generate certificates only after successful verification, review certificate diffs with the same rigor as `.mm` changes, protect them with CODEOWNERS, and use `mumei verify-cert --strict` as a certificate/source drift check. That strict check is certificate correspondence, not a fresh Z3 re-proof.

Manual edits to an adopted `.mm` create a new trusted-input/specification revision. Review contract clauses, re-run fresh verification, and do not reuse the original generated artifact hash as evidence for edited content. Host semantic equivalence is not proved by this workflow. Contract vacuity is also a separate question: `requires: true`, weak `ensures`, and trusted atoms need human or repository-policy review even when verification succeeds.

When the host hash differs, treat it as migration-provenance drift rather than proof failure: re-audit the host source, review any regenerated migration candidate, decide whether the adopted specification still represents intent, and update the manifest only through review. If there are zero candidates, the manifest may have zero entries; zero candidates is neither proof success nor proof failure. With multiple candidates, keep one manifest entry per function/candidate and verify the `.mm` file or import-closure module that contains it.

The template `.gitignore` excludes verifier-generated cache/report files and proof-certificate outputs by default so stale generated artifacts are not committed accidentally. Narrow those ignores only as part of a deliberate artifact policy.


## Branch protection and required checks

For production adoption, protect the default branch and require at least the audit-lane jobs `audit` and `verify-downloaded-evidence` as status checks. Require `verify-adopted-mm` only when retaining the optional post-adoption lane; do not require it if that workflow is deleted or disabled.

GitHub treats successful, skipped, and neutral required status checks as satisfied. Before the fail-closed artifact download/verification behavior introduced in this starter line, a skipped verification job could make missing verification look green. The current workflow fails closed when the evidence artifact is missing, but required checks are still repository policy rather than proof. If a consumer renames workflows or jobs, update the required-check names at the same time; otherwise branch protection may wait for a stale check or stop covering the intended lane.

A passing `verify-downloaded-evidence` job means downloaded-artifact integrity/consistency only. A passing `verify-adopted-mm` job means fresh `.mm` verification plus host-source drift checking only. Neither proves host semantic equivalence, proof correctness beyond the stated verifier lane, or absence of contract vacuity.

Use CODEOWNERS or equivalent review rules for policy/specification files. Example, to be adapted to the repository's owners and intentionally not included as an active template file:

```codeowners
audit-baseline.json @payment-spec-owners
.mumei/migration-adoption.json @payment-spec-owners
mumei/**/*.mm @payment-spec-owners
**/*.proof.json @payment-spec-owners
**/*.proof-cert.json @payment-spec-owners
```

Only add the certificate patterns if the repository deliberately adopts certificate distribution; certificates are not committed by default in this template.

## Evidence boundaries

Migration execution evidence is generated `.mm` acceptance evidence only. It is not proof that the host-language Python implements the same behavior. `contract_erosion`, when present in the pinned artifact, is additive tool-execution provenance rather than proof acceptance; `skipped_no_change` is explicit not-checked evidence, not success evidence.

The artifact verifier applies to artifacts produced with migration execution output and baseline generation enabled. It checks accidental corruption, missing files, count mismatches, path/hash mismatches, hidden companion loss, and role boundaries in the downloaded action artifact. After the pinned script is fetched, verification reads only local artifact files. It is an offline corruption/consistency check, not a malicious-tamper trust anchor. It does not establish artifact producer authenticity, does not prove host-language semantic equivalence, and does not independently re-run proof certificates or otherwise guarantee proof correctness. An optional `--mumei-bin` strict mode additionally verifies certificate/source correspondence via `mumei verify-cert --strict` when a trusted mumei binary is installed; that correspondence check is not a Z3 re-proof, not host semantic-equivalence proof, and not a contract-vacuity assessment. An optional `--reverify-z3` lane (requires `--mumei-bin`) additionally re-verifies the generated `.mm` with `mumei verify` against Z3 in a bounded temporary copy; it re-proves the `.mm` contracts independently but is still not host semantic-equivalence proof and not a contract-vacuity assessment.

Native distribution verification is a later stage for trusted `.mm` native bundles. Exact bundle layout and trusted build-ID validation intentionally are not part of this starter; see the [native distribution verification reference](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md#native-distribution-verification-reference) only after the audit/migration adoption path is working.
