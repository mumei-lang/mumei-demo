# GitHub Actions CI reference (10-minute adoption path)

Use the upstream composite action for the initial existing-code audit gate. The richer evidence-pack reference in this repository remains the migration/proof-pack example; it does not fabricate SARIF or baseline data.

For just an audit gate and an independent audit JSON/SARIF envelope check,
copy the [audit-only starter](../templates/audit-only-starter/) with its
hidden workflow. It does not set up migration evidence or a baseline.
Code-scanning upload is off by default for private repos without GitHub
Advanced Security; it does not affect the downloadable SARIF file. See
the [local adoption timing report](analysis/2026-12-06-fresh-consumer-ci-adoption-timing.md)
for the measured boundary; a fresh GitHub-hosted run was not reached.

## Updating the pinned action commit

When a new mumei-agent commit should be adopted, run `python3 scripts/update_mumei_agent_pin.py <full-40-hex-sha>` (`--dry-run` to preview, `--check` for a network-free consistency audit). The script verifies the commit resolves upstream with the composite action and artifact verifier files, rewrites the registered pin surfaces (including the audit-only starter workflow), and fails closed on any drifted or partial pin state — including a manually reintroduced verifier raw-URL pin in the workflow surfaces, which is a regression now that the payment verifier revision is derived from the action output. It does not touch the `mumei-version` toolchain axis or rewrite historical measurement pins. Boundary: the script only performs the mechanical propagation — a pin update PR must additionally prove the new pin's behavior in real consumer CI (as the summary/annotation/strict-verification waves did) before merge.

## Payment/ledger vertical quick start

The recommended first vertical is a small payment/ledger backend because its review questions map directly to preconditions, arithmetic rounding, balance invariants, and state transitions. The reusable repo-root starter is [`templates/payment-ledger-starter`](../templates/payment-ledger-starter/). It carries the canonical stdlib-only fixture at [`templates/payment-ledger-starter/src/payment_ledger.py`](../templates/payment-ledger-starter/src/payment_ledger.py), an empty `mumei.audit-baseline/v1` baseline, a two-job audit workflow skeleton, a payment-specific reviewer runbook, and a clearly separated optional post-adoption verification example. The post-adoption example is a human-reviewed trusted-input workflow, not host semantic-equivalence proof and not a way to pass a blocked generated artifact through unchanged. The fixture is intentionally small and is not a production-safe ledger: use it only to exercise the adoption path, then point `code-file` at your own payment module.

With the fixture and deterministic/no-LLM settings, the expected result is one high-priority migration hint for `split_cents`, one migration execution candidate named `split_cents` in `blocked` state, `review_required: true`, and a downloaded artifact that passes the pinned artifact verifier. `blocked` is retained review evidence, not an operational failure of the action.

Use this payment reviewer checklist before acting on the artifact:

- Check whether `recipient_count > 0` must become an explicit precondition or runtime validation for payout splitting; migration execution evidence does not decide that product requirement.
- Check the integer-split remainder policy in `payout_summary`; the generated artifact does not prove that the host Python implements the same rounding behavior.
- Check account-existence, negative-amount, and non-negative-balance requirements in `transfer_cents`; these remain human migration requirements even when a generated `.mm` candidate exists.
- Treat migration execution as generated `.mm` acceptance evidence only. It is not host semantic-equivalence proof, and `audit-baseline.json`/`generated-baseline.json` are CI policy rather than evidence.

Decision guide: use the starter composite-action path for the first ten-minute audit evidence/review-handoff loop; use the advanced evidence-pack reference only when you need the custom pack layout and reviewed reference certificate; use native distribution verification only later for trusted `.mm` native bundles. The pinned action includes migration contract-erosion provenance. `contract_erosion` is additive tool-execution provenance rather than proof acceptance, and a skip such as `skipped_no_change` is explicit not-checked evidence; in this no-LLM payment fixture it means the generated contract text did not change, so erosion comparison was not run. It is not a success condition for this first payment path and does not make migration execution anything more than generated `.mm` acceptance evidence.

## Starter workflow adoption path

1. Copy the contents of [`templates/payment-ledger-starter`](../templates/payment-ledger-starter/) into a throwaway consumer repository root, preserving the hidden `.github` directory. The template is already laid out as it should exist in the consumer repo. From a `mumei-demo` checkout, one copy command is `cp -a templates/payment-ledger-starter/. /path/to/consumer-repo/`; confirm that `.github/workflows/mumei-audit.yml` exists in the consumer repository before opening a pull request.
2. Review [`.github/workflows/mumei-audit.yml`](../templates/payment-ledger-starter/.github/workflows/mumei-audit.yml) before enabling it. It uses `mumei-audit@e9cae9ae4f00a9b6148bf13923f382add295361e`; the artifact verifier revision is derived at runtime from the action's `evidence_verifier_ref` output rather than a second manual pin, and the verify job fails closed when that output is not a full lowercase 40-hex commit SHA. Before production use, review the action and pin either that commit SHA or a newer immutable release ref; do not use a mutable branch ref such as `@develop` as a production dependency (the derived-verifier fetch refuses such refs).
3. Keep `audit-args` on one line: the composite action treats it as a space-separated argument list. `migration-execution-output` is optional but enabled in the starter because it makes the migration evidence handoff explicit. The path must be fresh on every run, stay inside the caller workspace, and use a `.json` filename; the action automatically adds `--auto-migrate` when needed and copies the JSON plus companion generated files into the evidence artifact. Do not commit or reuse that output path as a cache.
4. Open a pull request. The audit job writes a step summary, audit JSON, SARIF, logs, timing files, `generated-baseline.json`, and migration execution evidence in the `mumei-audit-evidence` artifact. The second job downloads that artifact and verifies it offline for the positive-path fixture smoke. That job runs even when the audit job fails (`if: always()` minus cancellation), because artifact integrity is independent of the audit verdict: the action uploads evidence with `if: always()` on audit exit 1/2 as well, a missing or partial artifact fails closed at the download step, and only a cancelled audit job skips verification. A passing verification job means artifact integrity only — never that the audit itself passed; the audit verdict is the audit job's own result.
5. The marked block from `BEGIN payment fixture smoke positive control` through `END payment fixture smoke positive control` contains the strict positive-candidate verifier invocation and exact `split_cents` assertion. When replacing the fixture with real source, delete that one marked block; the preceding generic artifact verification step remains and keeps `--require-hidden-companion`. That generic verifier still fails closed on zero candidates by default. A real repository can produce zero migration candidates; when that is acceptable, add `--allow-zero-candidates` explicitly to the generic verification step so artifact envelope/count/companion validation remains available. Zero candidates are not proof failure or proof success.
6. Review `migration-execution/migration_execution.json` with `status.json` and `generated-artifacts/` before acting on any migration candidate. Treat `ready_for_human_review` as a review queue and `blocked` as retained evidence gaps, not as independent CI failure classes. Use [`TRIAGE.md`](../templates/payment-ledger-starter/TRIAGE.md) to classify audit exit 1/2, artifact verification failure, active/suppressed findings, baseline adoption, SARIF visibility, and post-adoption verification boundaries. Use [`MIGRATION_REVIEW.md`](../templates/payment-ledger-starter/MIGRATION_REVIEW.md) as the ordered consumer runbook from artifact review through reviewed `.mm` adoption, manifest hash recording, and optional post-adoption verification.
7. Review the root `generated-baseline.json` entry in the downloaded artifact. `--write-baseline` refreshes the runner workspace output on every run but does not update the committed input baseline automatically. If the suppressed fingerprints are accepted as repository policy, copy the reviewed content into `audit-baseline.json` and commit it. Later runs pass it through `--baseline`; do not treat the baseline as evidence.
8. Optional: protect `audit-baseline.json` with CODEOWNERS or an equivalent review rule. It is CI suppression policy, so changes to it need the same explicit review as other merge-gate policy.
9. For production branch protection, require `audit` and `verify-downloaded-evidence` for the audit lane. Require `verify-adopted-mm` only when retaining the optional post-adoption lane. GitHub required checks treat successful, skipped, and neutral results as satisfied; the pre-#304 skipped-verification shape could therefore make missing verification look green. Even with the current fail-closed artifact verification, rename required-check entries whenever workflow or job names change. `verify-downloaded-evidence` pass is artifact integrity only, and `verify-adopted-mm` pass is fresh `.mm` verification plus host drift only; neither is host semantic-equivalence proof, broad proof-correctness evidence, or a contract-vacuity judgment. Protect `audit-baseline.json`, `.mumei/migration-adoption.json`, adopted `.mm` files, and any deliberately committed certificates with CODEOWNERS as shown in the starter README.
10. Treat [`.github/workflows/mumei-post-adoption.yml`](../templates/payment-ledger-starter/.github/workflows/mumei-post-adoption.yml) as a separate optional example, not as part of audit evidence generation. It freshly verifies the reviewed example `.mm` input and checks host-source hash drift against `.mumei/migration-adoption.json`. Certificates are not committed by default; `mumei verify-cert --strict` is optional certificate/source correspondence only, not a fresh Z3 re-proof. Manual `.mm` edits are new trusted-input revisions, host semantic equivalence remains unproved, contract vacuity remains a separate review question, and a blocked migration candidate is not adoption permission. Protect `.mumei/migration-adoption.json`, adopted `.mm` files, and any deliberately committed certificates with CODEOWNERS before production use.

A maintainer can reach evidence generation and review-handoff confirmation in about ten minutes for the small fixture. Human migration review is not included in that ten-minute target. The measured small-repo action runtime is much shorter than the human review loop; the first uncached run can still take longer because Python, uv dependencies, and the mumei installer are being populated.

This is a GitHub Actions CI-first path. The composite action provisions Python, uv, and the mumei toolchain on the runner, so the consumer workstation does not need Rust, Z3, LLVM, or sibling `mumei` repositories. `make setup` in this repository is maintainer setup for developing `mumei-demo`, not a consumer prerequisite, and full local reproduction of composite-action artifact semantics is outside the ten-minute path.

## SARIF upload to code scanning

The starter workflow uploads SARIF to GitHub code scanning (`upload-sarif: true`). This was validated end to end in the consumer pilot (mumei-audit-consumer-pilot#11); the measured behavior:

- The upload is an **information lane, never a gate**: the audit exit-code policy is unchanged and independent, and the upload step does not affect the audit verdict.
- The job needs `security-events: write` permission; it is declared on the audit job in the template.
- **Private repositories require GitHub Advanced Security** for code scanning. Public repositories need nothing extra. On a private repository without Advanced Security, set `upload-sarif: false` and remove the permission.
- A separate `mumei-agent audit` code scanning check appears on pull requests. Measured in the pilot: baseline-suppressed findings upload with `baselineState: unchanged` and do **not** surface as new PR alerts or annotations, even when the finding lines are part of the PR diff — suppressed rows do not spam consumer PRs.
- The Security tab itself could not be inspected with automation credentials in the pilot (code-scanning APIs require `security-events` read and the page requires sign-in). Perform a one-time human spot check of the repository Security tab after the first upload to confirm how alerts display there.
- **One upload per job per tool/category**: code scanning accepts only one `upload-sarif` run per job for a given tool-and-category combination (verified in upstream `validateUniqueCategory`, identical across the v3/v4 refs). The audit SARIF uses a fixed tool driver name, so a job that invokes the audit action more than once (for example the canonical consumer lane's initial plus baselined rerun) collides on the second upload unless either the upload is enabled on at most one invocation, or — at action pins that include the `sarif-category` pass-through — each invocation sets a distinct `sarif-category` (for example `initial` / `baselined`). Distinct categories publish both runs as separate analysis streams; alerts do not deduplicate across categories, so enable both uploads only when you deliberately want two streams. This was discovered in real CI when enabling the upload on both invocations of the consumer lane.
- The composite action internally references `github/codeql-action/upload-sarif@v4` at pins that include the v4 migration ([mumei-agent#1424](https://github.com/mumei-lang/mumei-agent/pull/1424)); earlier pins reference `@v3`, which is deprecated in December 2026. Consumers pick the migration up with action pin upgrades; no consumer workflow edit is needed.

## Verification coverage is not the audit verdict

`verification_status` is a per-file verification outcome, and its file-count distribution is the audit coverage signal. The audit exit code is the finding-policy verdict for the completed audit. They are related inputs to review, but they are not the same axis: an exit `0` means no active findings failed the configured policy, not that every file was verified, and an exit `1` means policy-failing active findings remain, not that coverage is zero.

For a directory audit, inspect the file-count distribution in `audit.json` before interpreting the red/green result. These are audit file counts, not line- or function-coverage measurements:

```bash
jq '.triage.counts' audit.json
```

If `triage` is unavailable or you want the raw per-file distribution, derive it directly:

```bash
jq '[.file_results[].verification_status] | group_by(.) | map({status: .[0], count: length})' audit.json
```

Record active finding counts separately before baseline review, for example:

```bash
jq '[.findings[] | select((.baseline // "new") != "suppressed")] | length' audit.json
```

On real source, many files can be `unverifiable` even when only a small number of active findings exists. Adopting those active findings into `audit-baseline.json` can change the finding-policy verdict to exit `0`, but it does not increase verified coverage and does not turn `unverifiable` files into verified files. The baseline is repository CI policy: it is neither evidence nor coverage.

Per-file display text such as `Audit passed` can coexist with `verification_status: unverifiable`. In that context `Audit passed` means the file did not produce a policy-failing finding under the current audit run; it does not mean the file was proved correct or even successfully verified. Read the adjacent `verification_status` before drawing a coverage conclusion.

Artifact verification is another separate lane. In the starter default lane, a passing downloaded-artifact verifier establishes artifact integrity/consistency only. Optional strict certificate-correspondence or independent generated-`.mm` Z3 reverification can strengthen generated-artifact checking, but neither proves host semantic equivalence and neither assesses contract vacuity.

Before baseline review, record active findings and coverage as separate facts. Then decide whether each active finding is a true source issue, accepted repository policy, or evidence that the audit could not model the host construct. The payment fixture is an intentional detection positive control for exercising this adoption path; it is not a substitute for real-source coverage evaluation.

For point-in-time measurements on real Python OSS source, including current false-positive classes and migration-evidence boundaries, see [`ADOPTION_EVIDENCE.md`](ADOPTION_EVIDENCE.md). Those measurements are reproducibility references, not stable product metrics.

### Per-function verification status (`function_verification`)

At pins that include the per-function projection change, each file result in `audit.json` carries an additive optional `function_verification` mapping from function name to one of four statuses:

- `verified`: the atom was emitted and verified with no failure diagnostic attributed to it;
- `refuted`: a `postcondition_violated` error diagnostic is attributed to the atom — Z3 counter-evidence against the code, the strongest per-function defect signal;
- `blocked`: the atom was excluded from verification by partitioned emission (malformed extraction) — no verification ran for it at all;
- `unverifiable`: the spec failed lowering, the run errored before per-atom verification, or the atom has no positive verification evidence.

Read it as a triage accelerator on top of the file-level status, not a replacement: the file-level `verification_status` rules are unchanged, and a file with any unchecked function still cannot be file-verified. The useful queries are which functions are `refuted` (act on these first — they carry counter-evidence), which are `blocked` (extraction broke; fix the source shape or treat as tooling gap), and how much of the file is `unverifiable` (coverage maturity).

Measured on the payment fixture at pins that include the refutation overlay change: `split_cents` reads `refuted` while the other five functions read `unverifiable` — the overlay attributes counterexample-backed refutation evidence per function even in the deterministic no-LLM path, so a `refuted` row is a precise, act-on-this-first pointer to the exact function carrying the defect. The `unverifiable` majority is still honest coverage information, not a regression: deterministic extraction rarely produces positive per-atom verification evidence, so `unverifiable` means "no positive evidence either way", consistent with the heuristic-extraction coverage limits elsewhere in this document. Per-function `verified` differentiation — proof that a function is clean, not merely the absence of refutation — remains primarily an LLM-backed or requirement-annotated-code feature. At pins before the overlay change, even refuted evidence collapsed to `unverifiable` per function; consumers on older pins should not expect the per-function `refuted` attribution.

### Actionable finding summary (`finding_summary`)

At pins that include the diagnostics compression change, `audit.json` carries an additive optional `finding_summary` at both directory level and per file result:

```json
{"schema": "mumei.audit-finding-summary/v1", "total": 21,
 "actionable": 1, "non_actionable": 20,
 "by_bucket": {"code_review": 1, "model_limitation": 20}}
```

`actionable` counts `code_review` and `spec_review` rows — evidence you can act on in your code or its documented intent. `non_actionable` counts `model_limitation` rows (clauses the mumei encoding could not represent — evidence about the audit tooling, not your code) and `operational` rows (audit-run failures). The underlying `findings` rows and their fingerprints are unchanged; this is a derived projection, not a filter.

Use it to size triage honestly: on encoding-heavy real-world source the majority of spec-area rows are typically model limitations, so raw finding counts overstate what you can act on. In the Wave 1 urllib3 measurement, 20 of 21 spec-area rows were encoding gaps, so the actionable count is about 5% of the raw total there. A CI gate on `finding_summary.actionable` is a stricter and more meaningful policy than a raw finding-count gate:

```bash
jq '.finding_summary.actionable // (.findings | length)' audit.json
```

The fallback keeps the pre-projection behavior for older pins. Measured on the payment fixture: `total: 2, actionable: 2, non_actionable: 0` — the fixture's intentional defect (`code_review`) and the spec precondition row (`spec_review`) are both actionable, as designed.

Relatedly, at pins that include the clause provenance change, each file result carries an additive optional `spec_provenance` mapping of function name to per-clause provenance (`docstring` / `annotation` / `inference` / `none` with exact quotes and line numbers where derivable). Read it to distinguish clauses that restate documented intent from detector inference before adopting a baseline entry: a `refuted` function whose clause is `inference`-sourced deserves a look at whether the detector guessed wrong, while a `docstring`-sourced clause is your own stated contract failing.

## Fresh consumer pilot runbook

Use a dedicated private throwaway repository for the first real consumer pilot. An existing repository branch is not a clean pilot because existing workflows, root files, branch protection, organization secrets, and Actions policy can change the result. Use a sandbox owner controlled by the pilot operator, such as an organization sandbox or personal account. The pilot repository should start empty, have no secrets, and use an owner whose Actions policy allows `actions/checkout`, `actions/download-artifact`, and `mumei-lang/mumei-agent`. The pinned composite action internally references `actions/setup-python@v7`, `astral-sh/setup-uv@v5`, `actions/upload-artifact@v4`, and `github/codeql-action/upload-sarif` (v4 at pins including the v4 migration, v3 at earlier pins); strict allowlist policies may therefore need those entries too. `github/codeql-action/upload-sarif` does not run when `upload-sarif` is false, but do not assume every policy evaluator ignores conditional internal steps. Branch protection is not required for the pilot; if it is enabled later, the relevant job names are `audit` and `verify-downloaded-evidence`.

Exact pilot runbook:

Before starting: the starter template enables SARIF upload to code scanning (`upload-sarif: true`). On a **private** repository without GitHub Advanced Security the upload cannot succeed. At action pins that include the upload-tolerance change, that failure is a visible `warning` annotation and the audit lane stays green — the upload is an information lane. At older pins the upload step failure fails the audit job even when the audit itself succeeds, so there decide before the first run: either enable code scanning on the repository, or edit `.github/workflows/mumei-audit.yml` after copying to set `upload-sarif: false` and remove the `security-events: write` permission. Public repositories need nothing here. Consumers with a compliance requirement to publish can opt into hard failure with `upload-sarif-required: true`. Note on evidence status: the warning lane's structure is pinned by the composite action's contract tests, but an actual warning emission has not yet been observed in real CI — on public repositories a permission removal does not fail the upload ([mumei-audit-consumer-pilot#15](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/15)), and the realistic failure environments (private without Advanced Security, or a fork pull request) need manual setup.

1. Create the empty private throwaway repository without a template or initial README.
2. Clone it, then copy the starter with `cp -a templates/payment-ledger-starter/. .` from a `mumei-demo` checkout.
3. Confirm that the repository contains exactly the starter shape: `.github/workflows/mumei-audit.yml`, `.github/workflows/mumei-post-adoption.yml`, `.gitignore`, `.mumei/migration-adoption.json`, `MIGRATION_REVIEW.md`, `README.md`, `TRIAGE.md`, `audit-baseline.json`, `mumei/payment/split_cents.mm`, and `src/payment_ledger.py`.
4. Commit those files and push `main`.
5. Create a pilot branch, push an empty commit or a small pilot note commit, and open a pull request. This branch-and-PR step is required: pushing the starter to `main` alone does not trigger the starter workflow because it listens only to `pull_request`.
6. Record the workflow run URL, setup/audit/total seconds, artifact entries and size, generated-baseline entry count, and whether the run was cold or a rerun.
7. Download or inspect the `mumei-audit-evidence` artifact and the two job results before interpreting the pilot.

Minimum success criteria are: the `audit` job runs to completion and reports `audit_exit_code=1` with the fixture's intentional `split_cents` floor-division defect active — one logical division defect surfaced as one high-confidence finding row (the violation row, with its `recipient_count=0` counterexample values embedded inline) alongside the spec-precondition row — the fixture defect is the detection positive control, so a first-run exit 1 is the audit working correctly, and the documented baseline-adoption flow is the management response — or `audit_exit_code=0` once that reviewed finding has been adopted into `audit-baseline.json`; the rendered step summary exists and includes migration execution evidence; `mumei-audit-evidence` is uploaded; `verify-downloaded-evidence` is not skipped and succeeds; the pinned offline verifier passes with the strict fixture flags; the fixture assertion sees one `split_cents` candidate in `blocked` state with `review_required=true`; and candidate `operational_error` count is zero. If the optional post-adoption workflow is retained, its `verify-adopted-mm` job should also pass for the example trusted input; that result is `.mm` verification evidence only, not host semantic-equivalence proof. A passing audit means no non-suppressed high-confidence code evidence failed the policy gate. It does not mean there were no findings, that the fixture is correct, or that proof succeeded. Symmetrically, the expected first-run exit 1 is detection evidence only; it is not a defect in the action, the template, or the artifact pipeline.

### Exact baseline adoption after a first-run exit 1

When the first-run audit exits 1 on active findings, adopt the reviewed baseline with this exact procedure. Do not improvise the ordering: the review step must precede the copy step, and the copy step must not hide operational failure.

1. Confirm the failure shape first: the `audit` job is red with `audit_exit_code=1` (a completed audit whose active findings failed policy) and `verify-downloaded-evidence` passes on the same run. If the audit exits `2` instead, that is operational or extraction failure — stop here and triage provisioning, source-path, or permission configuration; never baseline operational failure away. If artifact verification fails, treat the artifact as unusable for handoff; do not adopt anything from it.
2. Download the `mumei-audit-evidence` artifact from the failed run (the action uploads it with `if: always()`, so exit 1 does not withhold it).
3. Open the artifact-root `generated-baseline.json` and cross-check every fingerprint against the active finding rows in `audit.json`, the SARIF, and the PR annotations: each fingerprint must map to a finding a human has reviewed and accepted as repository policy. If the set includes an unintended finding, do not copy anything — fix the source or return to finding triage instead. Note the vocabulary split when cross-checking: `audit.json` marks a suppressed finding with `baseline: suppressed`, while the SARIF rendering of that same row uses `baselineState: unchanged` — and a `baseline: new` row renders as `baselineState: new`. The mapping is direct and one-to-one in the pinned implementation, but the literal word `suppressed` never appears in SARIF, so a reader who does not know the mapping can miss that `unchanged` rows are exactly the suppressed ones. When in doubt, confirm suppression in `audit.json` and use SARIF and annotations for location/message cross-checking.
4. Copy the reviewed content into `audit-baseline.json`. The default is the `generated-baseline.json` content verbatim (reformatting the JSON is fine, changing its meaning is not). Copying only a subset of the fingerprints is the exception, acceptable only when the rows left out are being fixed in source or triaged separately in the same change; never subset just to keep the diff small.
5. State in the commit message or PR review that the baseline is CI suppression policy, not evidence: it does not prove host-language semantic equivalence, contract non-vacuity, or correctness of the suppressed findings.
6. Push the adoption commit to the same PR or branch so the workflow reruns, then confirm: every adopted row is reported as suppressed, and no active high-confidence finding rows remain — when both hold, `audit_exit_code=0` and `verify-downloaded-evidence` is green. With a subset adoption or a pre-existing baseline, the suppressed total reflects the adopted rows plus any rows already suppressed before, and active `0` / exit `0` applies only when no policy-failing rows remain; rows intentionally left active must be the ones being fixed or triaged. A suppressed row is still reported in the artifact; adoption never deletes evidence.
7. When the `audit` job is a required status check, the first red run blocks merging until the adoption commit is pushed and the rerun passes. That is the intended behavior, not a workflow defect: required checks are repository policy enforcing exactly this review step.
8. Never copy fingerprints across repositories or checkouts: fingerprints depend on the auditing repository and layout, so a baseline generated in `mumei-demo` golden-path fixtures or in the starter template itself does not match a consumer repository. Generate and adopt the baseline inside the consumer repository only. This is also why the starter template baseline ships empty and must stay empty.
9. Never use baseline adoption to hide exit `2` operational failures or artifact-verification failures. Baseline suppression applies to reviewed finding rows only; operational and integrity failures have no fingerprints and must be fixed at their cause.

### Baseline hygiene for stale fingerprints

When a detector improvement or a source fix stops a finding from being generated, its adopted fingerprint stays in `audit-baseline.json` as a stale entry that never matches again. Stale entries are tolerated: evaluation is a membership test against the currently generated findings, so an unused fingerprint neither fails the gate nor blocks exit `0`. This is verified end-to-end in the consumer pilot ([mumei-audit-consumer-pilot#7](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/7)): after an upstream detector fix retired the fixture's encoding-gap row, the pre-existing three-fingerprint baseline — one entry stale — still evaluated to exit `0` with active `0` / suppressed `2` before any refresh.

Tolerated is not the same as free-to-keep. The hygiene policy is:

1. Remove a fingerprint at the next full baseline refresh once its finding has stopped being generated. A full refresh regenerates the complete current fingerprint set, so following the adoption procedure verbatim — copy the reviewed `generated-baseline.json` content wholesale — already drops stale entries. Do not merge the old and new sets.
2. Base removal on evidence that generation actually stopped: a reviewed fix merge or a reviewed detector change (for example a false-positive-precision fix in the pinned mumei-agent commit) that explains why the row no longer exists. Never delete entries blanket-fashion just because they look old or unused — a fingerprint can also stop matching because source layout, paths, or detector behavior regressed, and silent deletion would hide that regression as a pass.
3. If a stale entry is intentionally retained — for example while a removal decision is still being triaged — no re-evaluation or gate cost accrues, because unused entries are simply never matched. The cost is readability only: future reviewers cannot tell from the file alone whether an entry is live policy or residue, so prefer timely refresh over permanent retention.

A hygiene refresh does not require emptying the committed baseline. `--write-baseline` already regenerates the complete current fingerprint set on every run, so copying the reviewed `generated-baseline.json` over `audit-baseline.json` completes the refresh in one step — no intermediate red run is needed. Resetting `audit-baseline.json` to empty first, re-running the audit to exit `1` with all rows active, and then re-adopting is a different operation: a full re-validation loop that re-proves the detection positive control and the adoption path end to end (as done in [mumei-audit-consumer-pilot#7](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/7)). Run that loop when you want the verification, not as a hygiene requirement.

An action pin upgrade is a baseline review trigger. Detector changes can add, remove, or reshape findings, so after bumping the pin compare the freshly generated `generated-baseline.json` against the committed `audit-baseline.json` before deciding anything: fingerprints present in the generated set but missing from the committed file are new rows requiring triage before any adoption; fingerprints present in the committed file but absent from the generated set are stale-removal candidates whose removal still needs the evidence check from point 2 above. Do not merge the pin upgrade and a blanket baseline rewrite into one unreviewed change — the reviewer must be able to tell which differences came from the detector change and which came from source edits.

Re-measurement for that comparison must run inside a checkout of the consumer repository, against the file at its canonical repository-relative path. A fingerprint is keyed on the audited file's path relative to the outermost git checkout root (outside any git checkout it falls back to the invocation-working-directory-relative path), so identical file content audited at a different repository-relative path — for example a copy of `src/payment_ledger.py` measured inside the `mumei-demo` template tree, or a scratch copy outside a git checkout — produces entirely different fingerprints. The comparison then reports false drift: every row looks both stale and new even though nothing changed. This was observed in practice during [mumei-audit-consumer-pilot#13](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/13), where an initial comparison against a byte-identical template copy flagged total drift that disappeared when the audit was re-run against `src/payment_ledger.py` inside the pilot checkout. The machine and checkout location do not matter; the repository-relative path does.

The strict downloaded-artifact verifier flags are fixture smoke and require at least one blocked migration candidate; in the starter they are isolated inside the marked fixture-smoke positive-control block. At the pinned verifier commit, a real-source run that legitimately produces zero candidates can keep the verification job by deleting that marked block and passing `--allow-zero-candidates` together with `--require-hidden-companion` in the remaining generic verification step. Deleting the marked block alone does not implicitly allow zero candidates: the generic verifier remains fail-closed unless this explicit policy flag is added. That zero mode still validates the artifact envelope, schema and evidence boundaries, timing/provenance, zero count consistency, companion copy count, hidden companion round trip, and any configured forbidden literals; when the candidate list is empty it has no generated `.mm`, proof, or SARIF candidate claims to validate, while nonzero candidate claims remain subject to the existing path/hash validation. If migration candidates are required by repository policy, omit `--allow-zero-candidates` and add a repository-specific positive-candidate contract rather than reusing the payment fixture assertion.

After the pilot, close the PR, delete the pilot branch, and delete or archive the throwaway repository. Actions can also be disabled if the repository is retained. No secret cleanup should be needed because the pilot must not configure LLM secrets.

This pilot does not prove host-language semantic equivalence, artifact producer authenticity, or proof correctness. It does not validate real-repository zero-candidate behavior, SARIF/code scanning upload, or a ten-minute completion guarantee; cold cache runs and human migration review can exceed ten minutes. The starter workflows already listen to `workflow_dispatch`, so manual reruns are available without editing the workflow.

## Required permissions and SARIF behavior

`contents: read` is required for checkout. The starter verification job also needs `actions: read` to download the evidence artifact. `security-events: write` is required only when `upload-sarif` is true and GitHub code scanning is enabled for the repository. The SARIF file is still uploaded in the evidence artifact either way.

The quick start sets `upload-sarif: true` because the upload path was validated end to end in the consumer pilot and publishes the upstream-generated SARIF to code scanning as an information lane. In repositories without GitHub Code Security/code scanning (private repositories without Advanced Security), the upload can fail even when the audit itself succeeded, so set `upload-sarif: false` there. The SARIF file remains in the evidence artifact either way.

## Deterministic/no-LLM default

No LLM secret is required. Without `LLM_API_KEY` or `OPENAI_API_KEY`, audit uses the deterministic extraction path and records model limitations in the normal audit keys. The example explicitly empties both variables so an organization- or repository-level secret does not silently change the adoption gate into an LLM-backed audit. Do not pass secret values through action inputs or write them to artifacts.

## Baseline and fail-on operation

`audit-baseline.json` is input policy in `mumei.audit-baseline/v1` format. `--write-baseline` refreshes the complete fingerprint set on every run, and `--fail-on high-confidence` fails the gate only for non-suppressed high-confidence code evidence. At the pinned action commit, direct hardcoded-credential findings, direct credential-comparison timing-side-channel findings, qualifying unchecked Solidity low-level value-call or ERC20-like token-transfer results, and qualifying Python/Go credential-generation or Solidity winner-selection insecure-randomness findings are projected as high-confidence, so unsuppressed instances fail this gate. TypeScript lookup-capability insecure-randomness findings remain medium-confidence; other deterministic static-analysis findings retain their existing confidence projection. Audit exit `1` means finding-policy failure after a completed audit; exit `2` means operational or extraction failure. The composite action preserves the raw classification as `audit_exit_code` and fails only after writing artifacts and the summary.

The baseline is not evidence, does not remove findings from the underlying audit semantics, and must not participate in proof acceptance. Suppressions enter the repository only by human review of the generated baseline artifact. This adoption round-trip is continuously verified in the consumer golden path: `audit-action-consumer.yml` re-runs the audit with the generated baseline adopted as input policy and asserts that findings flip to `baseline: suppressed` rows in `audit.json` rather than disappearing, with no `new` active findings remaining.

## Advisory (warning-only) operation

Some adopters want findings visible without any gating effect — for example during an evaluation period before enforcing the audit as a required check. The composite action has no warning-mode input; the consumer-side mechanism is `continue-on-error: true` on the audit step, optionally followed by a surfacing step that translates the classification output into a warning annotation. This was validated end to end in a live-fire scratch repository (public, deterministic no-LLM, intentional division defects): the audit exited `1` with four findings, and the workflow run concluded green while every evidence surface stayed available.

Measured behavior of that pattern, including the parts that surprise:

- The workflow and job conclude green even when the audit exits `1` or `2`. `continue-on-error` converts the step failure into a non-failing outcome; `audit_exit_code` and the other step outputs still report the true classification, so a later step can branch on it with `if: always()`.
- **The composite action's enforce step still emits an error-level annotation** (`::error::mumei-agent audit exited with classification 1`) even though nothing is red. There is no consumer-side way to suppress that annotation today; expect error annotations on green warning-lane runs and treat them as the audit's honest classification report, not as a CI failure. If your organization cannot tolerate error annotations on green runs, warning-lane operation is not yet clean — the alternative is running the audit CLI directly rather than through the composite action.
- Findings remain fully observable: `audit.json`/`audit.sarif` in the evidence artifact, the rendered step summary, and — with `upload-sarif: true` — code scanning alerts, which upload independently of the step outcome.
- A warning lane is an evaluation-period posture, not an end state: nothing in the repository enforces review of the findings, and a permanent warning lane trains the team to ignore exactly the signal the audit exists to produce. Plan the transition to gated operation (or explicit baseline adoption) as part of adopting the lane.

## Composite action evidence map

The default artifact name is `mumei-audit-evidence`; setting `artifact-name` only renames that uploaded bundle. Its important entries are:

| Artifact entry | Role |
|---|---|
| `audit.json` / `audit.sarif` | Upstream audit report and its SARIF rendering for annotations. SARIF is not independent proof evidence. |
| `audit.stdout.log` / `audit.stderr.log` | Operational logs for extraction failures and diagnostics. |
| `generated-baseline.json` | Refreshed fingerprint policy when `--write-baseline` is used. It is CI policy input for human review, not evidence. |
| `timing/` | Raw timing files behind the step summary and timing outputs. |
| `migration-execution/migration_execution.json` | Optional upstream `mumei.migration-execution/v1` artifact copied from the requested fresh workspace path. |
| `migration-execution/generated-artifacts/` | Companion generated `.mm`, heal, verification, and proof-certificate files copied while preserving their paths relative to the original generated-artifact directory. They remain generated-contract evidence only. |
| `migration-execution/status.json` | Action-side collection status, count summary, and evidence boundary. |

Paths embedded in `migration_execution.json` are runner/workspace provenance and are not portable links in the downloaded artifact. Do not resolve those absolute paths locally; inspect the copied companions under `migration-execution/generated-artifacts/` instead.

Step outputs have distinct roles: `audit_exit_code` is the audit process classification (`0` no failing code evidence, `1` finding-policy failure, `2` operational/extraction failure); `setup_seconds`, `audit_seconds`, and `total_seconds` are timing evidence; `migration_execution_status` is the collection/precheck outcome (`not_requested`, `emitted_by_audit_cli`, or `operational_error`); `migration_execution_ready_count` is only the number of candidates in `ready_for_human_review` state; `migration_execution_operational_error_count` is the number of candidate-level `operational_error` states copied into the artifact. A candidate-level `operational_error` does not change `migration_execution_status` to `operational_error`; inspect the count output or `status.json` for that candidate state.

## Migration states are not CI failure classes

Migration execution `blocked` and `ready_for_human_review` candidate states are review routing evidence. `blocked` means the artifact retains a contract/provenance/evidence blocker for a human; it is not an operational CI failure and does not mean the audit CLI failed. `ready_for_human_review` means the generated `.mm` acceptance evidence is complete enough to review, not that the host code is equivalent or that the migration may merge without review. Candidate-level `operational_error` is different: the artifact and companion files are copied first, but the composite action then fails the job as its consumer policy. Use `migration_execution_operational_error_count` or `migration-execution/status.json` to distinguish that candidate failure from collection/precheck failure. The action still writes its summary and uploads the evidence artifact before the outer job fails; a caller job that consumes the count output in a later step must give the audit step an `id` and use an always-run condition such as `if: always()` on that consumer step. Do not add a separate CI failure merely because a candidate is `blocked` or `ready_for_human_review`.

In the deterministic no-LLM starter configuration, a candidate blocker reading `heal completed with errors` is the expected fixture outcome, not an environmental malfunction: the self-healing loop has no LLM backend in that configuration, so it terminates with errors after attempting repair, and the unhealed generated draft remains in place. This blocker does not weaken the artifact's review-evidence role — the generated `.mm` is best-effort review input either way — and it does not indicate a provisioning problem. If it appears in a run that was intended to use an LLM-backed audit, then it is a signal worth investigating instead.

## Audit next steps and type-fidelity blockers

For a directory audit, top-level `next_steps` is a triage summary. When underspecified-intent rows exist, they are aggregated into one count-oriented row there, while the full per-file subject lists remain in `file_results[].next_steps`. Read `file_results[].next_steps` before editing specifications, and do not build automation that depends on the number of top-level `next_steps` rows: aggregation changes row cardinality without changing the retained per-file detail.

A migration execution blocker beginning `generated skeleton types do not faithfully represent host types:` means the generated skeleton could not faithfully map one or more host parameter or return annotations. The generated `.mm` remains best-effort review evidence, not host semantic-equivalence proof. Inspect the unrepresentable or unannotated parameter/return types in the host source and design the contract/type mapping manually before adoption. The payment fixture's `split_cents(amount_cents: int, recipient_count: int) -> int` is fully annotated with known types, so this blocker normally does not appear in the starter fixture; if it does appear there, investigate the tool/output drift rather than treating it as expected fixture behavior.

## Verifying a downloaded action artifact offline

The composite action repository carries a small stdlib-only verifier for accidental artifact corruption, missing files, count mismatches, path/hash mismatches, and hidden companion loss. It applies to artifacts produced with `migration-execution-output` and `--write-baseline` enabled, as in the golden path above. By default it still expects at least one blocked or ready migration candidate; an artifact from an audit run that omits migration execution or baseline generation is outside this verifier's contract and is expected to fail its required evidence checks. For a real-source artifact whose zero-candidate result is acceptable, `--allow-zero-candidates` explicitly relaxes only the positive-candidate requirement while retaining envelope, count, schema, boundary, provenance, companion, hidden-file, and configured forbidden-literal validation. It is not a malicious-tamper trust anchor by itself. It does not establish artifact producer authenticity, does not prove host-language semantic equivalence, and does not independently re-run proof certificates or otherwise guarantee proof correctness. Passing `--mumei-bin` with a trusted mumei binary (the golden-path consumer workflow installs the pinned toolchain with `install.sh --version v0.7.1` and passes `$HOME/.mumei/bin/mumei`) additionally runs `mumei verify-cert --strict` on each validated generated-`.mm`/proof-certificate pair. That strict mode verifies certificate/source correspondence only: it is not a Z3 re-proof, not host semantic-equivalence proof, and it does not assess contract vacuity of trivially generated skeletons. Passing `--reverify-z3` together with `--mumei-bin` adds a second, independent lane: the generated `.mm` is copied into a bounded temporary directory and re-verified with `mumei verify` against Z3 directly. This lane re-proves the `.mm` contracts themselves but is still not host semantic-equivalence proof and says nothing about contract vacuity; the two lanes are independent and both fail closed. Within the consumer workflows no manual verifier pin is needed because the revision is derived from the action output. For a standalone manual run outside those workflows, pin it to the same immutable action commit, then run it against the downloaded artifact directory:

```bash
curl -fsSL https://raw.githubusercontent.com/mumei-lang/mumei-agent/e9cae9ae4f00a9b6148bf13923f382add295361e/.github/actions/mumei-audit/scripts/verify_audit_evidence_artifact.py \
  -o verify_audit_evidence_artifact.py
python3 verify_audit_evidence_artifact.py /path/to/downloaded/mumei-audit-evidence
```

The verifier checks the action artifact layout, migration execution counts and boundaries, and generated companion path/hash claims. It treats the baseline as CI policy and migration execution as generated `.mm` acceptance evidence only.

This repository's [audit action golden-path consumer workflow](../.github/workflows/audit-action-consumer.yml) runs the documented no-LLM path with `upload-sarif: true`, downloads the resulting artifact in a separate job, and verifies it with the same pinned script.

## Native distribution verification reference

The integration workflow validates `mumei-agent verify-distribution` against the trusted fixture source [`scenarios/native_observations_accept/src/main.mm`](../scenarios/native_observations_accept/src/main.mm). CI builds the native bundle during the job, writes the producer-observed `sha256(native-bundle.json)` to `trusted-build-id.txt` as a simulated independent trusted channel, reads that file back for the consumer verifier invocations, and validates the role-separated JSON with [`scripts/check_verify_distribution_reference.py`](../scripts/check_verify_distribution_reference.py). No binary bundle is committed.

The consumer invocations pass `--require-exact-bundle-layout` because this reference validates the raw `mumei native-bundle build` output shape. The validator also requires undeclared extra-file and symlink probes to fail verification. That exactness is not a packaging policy: downstream packaging may add README, LICENSE, install scripts, or other metadata around a raw bundle, but those packaged layouts are outside this raw-bundle reference and must not use this exact-layout option without a separate packaging manifest. This reference intentionally does not generate packaging metadata.

In real adoption, the publisher must obtain the build ID at build time — the `mumei native-bundle build` output includes it, and `sha256(native-bundle.json)` in the trusted build environment is equivalent — and distribute it through an independent integrity-protected channel such as signed release notes, a reviewed lockfile, or separately approved release metadata. The consumer passes that externally supplied value as `--expected-build-id`. Recomputing a hash from the downloaded artifact is a consistency check only; it is not a trust root and must not be substituted for the trusted channel.

Treat the input cases as UX/provenance categories rather than new verifier verdicts: a wrong ID is a well-formed trusted input that does not match the artifact; an untrusted ID lacks independent provenance (for example it was copied from or recomputed over the same untrusted download); an unknown ID is missing, empty, or malformed. Fix untrusted or unknown input before verification. These categories do not add verdict, role, or status vocabulary.

This validation is role-separated orchestration, not a deep acceptance fold. It is not a unified verdict, not a proof grade, and not reusable evidence. `proof_certificate`, `native_source_llvm`, `artifact_reproduction`, and `runtime_observation` remain distinct roles; adapter evidence is outside the verifier's scope and must not be folded into proof, native, or runtime evidence.

Runtime observation is off by default because it executes the reproduced program. The runtime-on validation in this CI lane is an explicit opt-in for this checked-in trusted fixture source and the bundle built from it only. Do not reuse that lane as unconditional execution of external input artifacts. The verifier keeps the existing attempt timeout/memory-bound mechanism rather than weakening it.

The negative validation uses a wrong externally supplied build ID and requires the native source/LLVM and artifact reproduction roles to remain `inconclusive` with `unclaimed_exit_outcome`; it must not become false acceptance.

## Timing evidence

The composite action exposes `setup_seconds`, `audit_seconds`, and `total_seconds` and prints them in the job summary. The upstream selftest runs it against `examples/ci-small-repo` in [`.github/workflows/mumei-audit-selftest.yml`](https://github.com/mumei-lang/mumei-agent/blob/develop/.github/workflows/mumei-audit-selftest.yml).

Public selftest measurements on 2026-11-27 were:

| Run | Setup | Audit | Total |
|---|---:|---:|---:|
| [46033169687](https://github.com/mumei-lang/mumei-agent/actions/runs/46033169687) | 5s | 1s | 6s |
| [46032329900](https://github.com/mumei-lang/mumei-agent/actions/runs/46032329900) | 6s | 2s | 8s |
| [46032056927](https://github.com/mumei-lang/mumei-agent/actions/runs/46032056927) | 6s | 2s | 8s |
| [46030640617](https://github.com/mumei-lang/mumei-agent/actions/runs/46030640617) | 5s | 1s | 6s |

These are warm-cache small-fixture measurements, not a universal SLA. A cold cache, large source tree, language-specific extraction, or optional LLM-backed audit can take longer. The action's own summary is the evidence surface adopters should cite for their repository.

## Enabling LLM-backed audit

Heuristic-only extraction is a near-no-op on real-world files (measured: zero findings on a 1526-line urllib3 file where LLM-backed extraction produced 45 — see the spec ambiguity lane guidance in TRIAGE). Meaningful audit value requires an LLM key. Setup:

1. Add your API key as a GitHub Actions secret (for example `LLM_API_KEY`) and pass it to the audit job through job-level or step-level `env` — the composite action does not forward secrets itself, but job-level `env` is inherited by all composite action steps:

```yaml
audit:
  runs-on: ubuntu-latest
  env:
    LLM_API_KEY: ${{ secrets.LLM_API_KEY }}  # your secret name here
```

2. **Provider compatibility pitfall**: the audit client expects an OpenAI-compatible API. If your key is an OpenRouter key, a direct OpenAI endpoint returns 401 — you must also set the base URL and an OpenRouter-style model name:

```yaml
  env:
    LLM_API_KEY: ${{ secrets.LLM_API_KEY }}
    LLM_BASE_URL: https://openrouter.ai/api/v1
    LLM_MODEL: openai/gpt-4o
```

Without `LLM_BASE_URL`, OpenRouter keys fail authentication; without the provider-prefixed model name (`openai/gpt-4o`, not `gpt-4o`), model resolution fails. Direct OpenAI keys need neither override (the default model is `gpt-4o`).

3. Cost expectations, honestly stated: LLM-backed audit time is roughly flat at **~12 seconds per file** regardless of file size (extraction is batched per file). At pins that include the `llm_usage` observability change, `audit.json` carries a top-level `llm_usage` field with cumulative token counts: `calls`, `prompt_tokens`, `completion_tokens`, and `total_tokens`. The field is `null` when no LLM calls were made — distinguish that from zero recorded usage, since `null` means the deterministic path ran and no money was spent at all. To estimate cost, multiply the token counts by your provider's current per-model rates (pricing is deliberately out of scope for the audit output because rates change); for example at hypothetical rates of 3 USD per million prompt tokens and 15 USD per million completion tokens, a run recording 50000 prompt and 5000 completion tokens costs about 0.22 USD. The counts are cumulative per audit process, so a directory audit's `llm_usage` covers every file in one number — use per-run comparison, not per-file attribution. Scale implications beyond ~45-50 files per job are in the matrix section below.

### Opting in: nondeterminism, evidence verification, and cost

**LLM extraction is nondeterministic — output can change run to run, and this is fundamentally incompatible with count-pinned evidence verification.** Observed live in [mumei-audit-consumer-pilot#18](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/18) (evidence run [46221447142](https://github.com/mumei-lang/mumei-audit-consumer-pilot/actions/runs/46221447142)): with the LLM-backed path enabled, the audit lane completed successfully and findings shifted from the deterministic profile (2 rows) to the LLM profile (6 rows) — while `verify-downloaded-evidence` failed, because that lane's strict fixture assertions are pinned to exact deterministic finding counts. There is no way to keep both: a verification lane asserting exact counts cannot accept a nondeterministic producer.

If you opt in to LLM-backed audit, choose one:

- Conditionally skip or relax the strict verification lane for LLM-enabled runs (weakest, but honest about what is being given up);
- Operate LLM findings under a separate, tolerance-based review practice instead of count-pinned verification;
- Keep the canonical deterministic default for CI gating and run LLM-backed audits as advisory, non-gating lanes.

The canonical template stays deterministic by default for three reasons: every CI run with an LLM key spends API money, nondeterministic extraction collides with baseline operations and evidence verification, and reproducibility is the foundation of the consumer verification chain.

**Provider configuration is not stable knowledge — verify it when a run fails.** API keys rotate and the same logical key may be re-issued for a different provider: during the pilot validation the key format changed between OpenAI-direct and OpenRouter within a day, each returning 401 against the other's endpoint. If extraction suddenly fails with 401, re-check whether `LLM_BASE_URL` and the model name format (`gpt-4o` vs `openai/gpt-4o`) still match the current key's provider before debugging anything else.

Cost calibration from measured runs (2026-11-29): a small fixture file cost about $0.014 per audit and a 1526-line urllib3 file about $0.051, putting a 100-file repository roughly in the $1.5-5 range per full audit run; cached extraction hits cost nothing. Treat these as order-of-magnitude calibration, not pricing guarantees — model pricing and extraction behavior both evolve.

### Body porting (`--enable-body-port`): measured characteristics

Body porting asks the LLM to port each function body to Mumei and verifies the port against the extracted contract — the only audit mode that produces proof-backed defect evidence (refuted ports with counterexamples) rather than contract-quality signals. Measured 2026-11-29 on direct OpenAI `gpt-4o`:

- **It breaks the flat ~12s/file timing.** Cost scales with function count, not file size alone: the 51-line payment fixture took 15.5s, while the 1526-line urllib3 `response.py` took **58.8 seconds** (73 port attempts). Plan matrix sharding around function-dense files when enabling it.
- **Outcome distribution is honest but sparse.** Of 73 port attempts on the urllib3 file: 4 proven, 2 refuted, 34 inconclusive (mostly syntax errors in the generated `.mm`), 33 not_ported ("the LLM could not express the function in Mumei"). The two refuted ports — division-by-zero counterexamples in `release_conn` and `close` — are real defect evidence no lighter audit mode can produce. Expect most functions to be inexpressible or inconclusive today; the value is in the few refuted/proven rows.
- **Best fit is targeted application, not whole-repo default.** Because cost and inconclusive volume scale with function count, the practical pattern is enabling body porting for high-risk functions or files rather than repository-wide — the default-off posture is correct for general CI.
- **New exit-2 mode**: a ported `.mm` can crash verification itself (`mumei verify did not produce a verification report`), which surfaces as operational failure exit 2 — not a finding. Triage it as a tooling limitation of the port pipeline, same class as other operational failures.
- **Cost accounting**: at pins that include the body-port usage recording change, `llm_usage` covers the body-port calls as well as extraction, so token counts reflect the real spend of a body-port-enabled run. At earlier pins the body-port calls were invisible to `llm_usage` and recorded usage significantly understated actual API spend — a consumer reading cost from an older pin's artifacts should treat body-port cost as unmeasured. Because dozens of port attempts can fire per file, expect body-port token volume to dominate extraction volume when enabled.

## Scaling to large repositories: the matrix pattern

This section is a practical guide for when a consumer repository outgrows a single audit invocation — most adopters do not need it. The single-file audit lane is sufficient at the scale of this template, the specimens corpus, and the five-repository measurement corpus; do not add matrix complexity before you hit the actual constraint.

The measured constraint: the composite action audits one `--code-file` target per invocation, and LLM-backed audit time is roughly flat per file at about **12 seconds** (measured 2026-11-29: a 51-line fixture took 13.2s and a 1526-line urllib3 file took 11.9s — extraction is batched per file, not per line). With the template's `timeout-minutes: 10`, a single job covers roughly **45-50 files serially**. Heuristic-only (no LLM key) audits are far cheaper at about 1 second per file, but see the TRIAGE guidance: heuristic-only extraction is a near-no-op on real-world files, so the LLM-backed number is the one to plan around.

When a repository exceeds that budget, shard with a matrix so each job stays under the timeout:

```yaml
audit:
  strategy:
    fail-fast: false
    matrix:
      shard: [0, 1, 2, 3]
  steps:
    - uses: actions/checkout@v4
    - name: Select shard files
      id: shard
      run: |
        find src -name '*.py' | sort | awk -v n="${{ matrix.shard }}" 'NR % 4 == n' > shard-files.txt
    # then audit the shard — either point one invocation at a shard directory,
    # or loop one invocation per file
```

If a shard loops several invocations in one job, each invocation uploads under the same tool category and they collide (one upload per job per tool/category). Either set a distinct `sarif-category` per invocation, set `upload-sarif: false` on all but one, or prefer directory-target invocations so each shard uploads exactly once.

Design notes that matter for correctness:

- **Upload uniqueness is per job per tool/category.** Because each matrix shard is a separate job, every shard may upload its own SARIF without colliding — no `sarif-category` separation is needed *across shards*. The category input only matters when you run multiple audit invocations inside one job.
- **Artifact names must differ per shard.** The action's `artifact-name` input is fixed; matrix jobs uploading under the same name race. Pass a shard-suffixed name (for example `mumei-audit-evidence-${{ matrix.shard }}`).
- **The baseline is a shared checked-in file and does not race** — matrix jobs only read it during audit. Baseline writes happen in a separate adoption step, never in parallel shards.
- **Use `fail-fast: false`**: one shard's findings must not cancel the others, or you lose per-file triage signal.
- Verification lanes (`verify-downloaded-evidence`) need a small adaptation: either verify each shard artifact in a matrix mirroring the audit, or add a merge step that downloads all shard artifacts. Neither is implemented in this template — treat that as consumer-side design work when you adopt the pattern.

## Advanced evidence-pack reference

This repository carries a working migration/proof evidence-pack implementation in [`scenarios/ci_evidence_pack`](../scenarios/ci_evidence_pack/README.md) and validates it with [`.github/workflows/audit-evidence-pack.yml`](../.github/workflows/audit-evidence-pack.yml). Its copyable workflow is [`scenarios/ci_evidence_pack/reference/workflows/mumei-audit.yml`](../scenarios/ci_evidence_pack/reference/workflows/mumei-audit.yml).

Use that advanced reference when the adoption is ready to add `migration_plan.json`, a reviewed reference `.mm` certificate, a hash manifest, and explicit evidence-boundary metadata. It intentionally invokes the audit CLI directly rather than the composite action because it owns a custom pack layout; use the composite action quick start for the shorter initial audit gate.

### End-to-end chain-evidence lane

[`chain-evidence.yml`](../.github/workflows/chain-evidence.yml) runs a fixture-safe source → certificate → native-bundle → machine-TV pass on mumei `develop` (including #1600's consumed-input digests), builds the mumei-agent audit evidence pack from `develop`, and retains the fixed bundle for one `GO01-D02` machine-TV benchmark row. The reviewed `divide` reference atom joins the pack's proof certificate to the chain and bundle certificates by content hash; the independent checker recomputes the joins and replays both strict certificate checks, `native-bundle verify`, strict audit-reference certificate validation, and `accept-object` for the retained benchmark bundle. The benchmark build ID is not reproducible, so it is checked only against the retained record; corpus and stability pins are reviewed repository inputs, and this lane retains one case rather than the full corpus. Tamper controls change `program.o`, the reference certificate's `divide` hash, and the benchmark row's build ID, and add a stray root file to check the outer directory closed world. The pack verifier owns the nested `audit-pack/` file set. Audit findings join a migration candidate by function name only and do not establish host-code semantic equivalence (the S7 limit).

## What the evidence pack proves

| Artifact | Meaning |
|---|---|
| `audit.json` | Current audit CLI output for existing code, including `verification_status`, `cross_validation_gaps`, `next_steps`, `migration_hints`, canonical `artifact_paths`, closed `artifact_roles`, and role-specific evidence boundaries |
| `audit.sarif` | Upstream audit CLI SARIF rendering of audit findings for CI annotation; not independent evidence |
| `audit-baseline.json` | Repository-local CI suppression policy refreshed by the audit CLI; not evidence |
| `migration_plan.json` | Human-review migration plan derived only from `migration_hints`, with the same artifact path/role metadata and a migration-scaffold boundary |
| `migration_execution.json` | Optional upstream `mumei.migration-execution/v1` generated-`.mm` acceptance artifact when the pinned audit CLI supports it; absent rather than fabricated otherwise. The manifest hashes companion generated files under the migration-execution metadata without assigning them proof-certificate or adapter-observation roles |
| `reference.proof.json` | Proof certificate for the reviewed reference `.mm` contract only |
| `manifest.json` | Schema, input/artifact hashes, canonical `artifact_paths`, closed `artifact_roles`, SARIF/baseline/fail-on metadata, and evidence boundary |
| `summary.md` | Human-readable job summary |

## What it does not prove

- Audit output and its SARIF rendering are not proof certificates.
- A migration hint or skeleton is not evidence of completed migration.
- Migration execution evidence proves only generated `.mm` contracts as written. It is not host semantic-equivalence proof; partial artifacts are not completion evidence, generated proof certificates are not relabeled as the reviewed reference certificate role, and unbound host diagnostics are not adapter observations.
- Baseline suppression is CI policy, not evidence removal, proof acceptance, or a verdict-boundary change.
- The reference `.mm` certificate does not prove semantic equivalence with Python or another host-language implementation.
- No native bundle is present or implied by this audit/migration evidence pack.
- No adapter observation is present or implied by this audit/migration evidence pack; runtime observations must not be folded into proof evidence.

`artifact_paths` is the canonical ordered list of pack files present for the detected CLI capability in `audit.json`, `migration_plan.json`, and `manifest.json`, including `manifest.json` itself. The manifest's `artifacts` hash rows cover every canonical pack file except the self-referential manifest; files inside the migration execution companion directory are hashed separately under `migration_execution.generated_artifacts` rows containing `path`, `sha256`, and `bytes`. `artifact_roles` is the closed v2 role map: `audit_report` points at `audit.json` and `audit.sarif`, `migration_plan` and `proof_certificate` point at their respective files, `migration_execution` points at `migration_execution.json` only when emitted, `ci_policy` points at `audit-baseline.json`, and `native_bundle`/`adapter_observation` are empty lists. Treating those absent roles as present, pointing them at audit/migration artifacts, or treating `ci_policy` as evidence is a schema/policy regression rather than evidence acceptance.

## Reviewer checklist

- Open `summary.md` first.
- Confirm the job used deterministic/no-LLM audit unless LLM extraction was explicitly approved.
- Confirm `audit.sarif` and `audit-baseline.json` are upstream CLI outputs, not repository-generated fabrications.
- Treat `audit-baseline.json` as `ci_policy`, not evidence, and review every suppression change.
- Treat `migration_plan.json` entries as `human_review_required`.
- Treat every migration execution candidate as `review_required` even when `ready_for_human_review`; never read it as host semantic-equivalence proof.
- Treat `reference.proof.json` as proof only for the reviewed reference `.mm` contract.
