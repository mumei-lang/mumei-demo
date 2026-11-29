# Audit failure triage

Use this page when the starter workflow turns red or when artifact verification and the audit verdict appear to disagree. It is an operational triage guide, not proof semantics. Migration candidate review details belong in [`MIGRATION_REVIEW.md`](MIGRATION_REVIEW.md); CI inputs and evidence boundaries belong in the CI reference linked from [`README.md`](README.md).

## First classify the red lane

| Signal | Meaning | First action |
| --- | --- | --- |
| `audit` job failed with exit `1` | The audit completed, but active findings failed the configured `--fail-on high-confidence` policy. | Open the audit summary, `audit.json`, SARIF artifact, and step annotations. Review active findings before changing source, baseline, or policy. |
| `audit` job failed with exit `2` | Operational or extraction failure, not a completed finding verdict. | Inspect action logs, source-path/language configuration, installer/provisioning errors, and workflow permissions. Do not baseline operational failure away. |
| `verify-downloaded-evidence` failed | The downloaded evidence artifact is missing, corrupt, inconsistent, or outside the verifier contract. | Treat artifact evidence as unusable for the normal handoff until the artifact problem is understood. Artifact verification is integrity/consistency only. |
| `verify-downloaded-evidence` passed while `audit` failed | Artifact integrity is acceptable, but the audit verdict itself is failing. These lanes answer different questions. | Use the artifact for triage, but do not interpret artifact pass as audit success. |

The audit job's red/green state is the audit verdict lane. The verification job's red/green state is artifact integrity/consistency only. Neither is host semantic-equivalence proof.

For real source, also separate finding policy from verification coverage before baseline review. `verification_status` is a per-file verification outcome/coverage signal, while audit exit `0`/`1` is the configured finding-policy verdict. Use the [verification coverage is not the audit verdict](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md#verification-coverage-is-not-the-audit-verdict) section for the exact `audit.json` inspection commands. A majority of `unverifiable` files can coexist with few active findings; baseline adoption does not increase verified coverage.

## Exit 2 worked example: extraction failure is not a finding

Worked example from a fault-injection probe in [mumei-audit-consumer-pilot#17](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/17) (evidence run [46217315931](https://github.com/mumei-lang/mumei-audit-consumer-pilot/actions/runs/46217315931)), which pushed a deliberate Python syntax error into the audited file. Observed behavior, matching the designed semantics:

- The audit classification is `2` regardless of `--fail-on` policy: operational/extraction failure is fail-on-independent, so `audit_exit_code` is `2` even where a completed audit with the same findings would have exited `1` or `0`.
- The extraction failure surfaces as a `notice` annotation (`No Mumei atoms were generated from the extracted forge task spec`), not as a finding row to triage. Anything in the `operational` triage bucket is environment/tooling evidence, never a code finding — do not baseline it, do not count it as detection evidence.
- The enforce step fails the job with `::error::mumei-agent audit exited with classification 2`. Red here is correct: the audit did not complete, so no verdict exists.
- **Expect lane cascades, and read them bottom-up from the audit job.** In the probe, `verify-downloaded-evidence` also failed because the extraction failure left the artifact incomplete (missing `generated-baseline.json`), and `verify-adopted-mm` failed on host hash drift because the source file changed. Neither failure is an independent problem: both are correct lane behavior downstream of the broken audit. Start at the `audit` job log, not at the verification lanes.

Consumer response procedure, in order:

1. Read the `audit` job log for the operational error or extraction notice first — it names the failing stage (provisioning, extraction, verification tooling).
2. Check whether the cause is in the audited source (a syntax error or unparsable file you just pushed — revert or fix it), in the environment (installer/provisioning/toolchain errors — re-run once, then inspect the action pin and runner), or in configuration (`code-file` path, `language`, workflow permissions).
3. Only after the audit completes cleanly (exit `0` or `1`) resume finding triage. An exit `2` run produces no reviewable verdict, and its artifact may be partial — do not adopt baselines or migration evidence from it.

## LLM-backed audit: the spec ambiguity lane

LLM-backed extraction (`LLM_API_KEY` set) engages real-world files far more deeply than the deterministic heuristic path — measured on urllib3 `response.py` (1526 lines, 82 functions): heuristic extraction produced **zero** findings (effectively a no-op), while LLM-backed extraction produced 45 findings in about 12 seconds. Without an LLM key, expect audit value on real-world code to be very limited; treat a clean heuristic-only audit as weak evidence, not as absence of defects.

Most LLM-backed findings on real-world code land in the `spec_review` triage bucket as **spec ambiguity (missing_requirement)** rows, severity `warning`, confidence `medium`. Measured distribution on that file: all 45 rows this class, split 28 `requires` / 17 `ensures` across 19 distinct atoms. Understand what they are before acting on them:

- They are **contract-quality signals, not defects**. A missing_requirement row means the extracted contract clause is trivial because no requirement text (docstring, annotation, requirement spec) mentions the atom. Nothing here says the code is wrong.
- They are **consumer-actionable in a uniform way**: the row names the atom and clause, and the fix is on the consumer side — add requirement text (docstring or annotation) covering that atom. Rows disappear as requirement coverage improves; better requirement text also improves extraction precision for everything else.
- High volume is normal on first adoption of an undocumented codebase. Prioritize by coverage impact, not by row order: atoms missing **both** `requires` and `ensures` coverage first, then atoms on hot paths. Rows about trivial getters rarely change audit outcomes.

A neighboring lane you will also see under LLM-backed audit: **"spec precondition assumed, not enforced"** rows (same `spec_review` triage bucket, category `spec`). These mean a contract was extracted for the function, but the verification did not establish that callers or the body actually enforce the precondition. They are not defects either — they mark contract assumptions the proof could not discharge. Treat them as input to the same decision: either strengthen requirement text/annotations so enforcement becomes provable, or accept the assumption as a documented trust boundary. Do not confuse them with refuted-contract findings (`code` category), which are real defect evidence.

Baseline policy for this lane: unlike accepted noise (where baseline adoption records a reviewed tool limitation), spec ambiguity rows are **work-in-progress signals** — the intended end state is that they disappear through better requirement text, not that they are permanently suppressed. Recommended policy: do **not** baseline-adopt them wholesale at first sight; baseline individual rows only when you have decided the atom genuinely needs no requirement (e.g. internal helpers), and record that reasoning as the adoption provenance. Bulk-adopting this lane silences exactly the signal that measures your contract coverage maturity.

## Code scanning alert lifecycle: what fixing a defect does

Validated end-to-end in [mumei-audit-consumer-pilot#20](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/20): a code finding that is genuinely fixed disappears from the next SARIF upload, and GitHub closes the corresponding alert as fixed — alerts are keyed per tool/category/ref, and an alert absent from the next upload for the same stream is auto-closed. In the probe, adding a `recipient_count <= 0` guard to `split_cents` took the audit from the division finding present (SARIF results uploaded) to zero findings and zero SARIF results, with the audit lane green. You do not close mumei audit alerts manually: fix the code, let the next run close them.

Residual human verification note: direct API confirmation of the alert state transition (`code-scanning/alerts` returning `fixed`) was not observable in the probe because the integration token lacks `security-events` read (HTTP 403) — the upload presence/absence chain is artifact-verified, and the auto-close step is GitHub's documented behavior. A one-minute human spot check of the Security tab after your first real fix is the cheap way to close that gap once.

**Fixing defects interacts with strict verification lanes.** The probe surfaced a broader fact: even a *correct* fix — findings dropping to zero, exactly the outcome you want — failed the pilot's `verify-downloaded-evidence` lane, because strict fixture assertions are pinned to the expected finding profile of the unmodified fixture. Count-pinned evidence verification is therefore not only incompatible with LLM nondeterminism (see CI_REFERENCE): it is incompatible with the defect-fix lifecycle itself under deterministic operation too, whenever the pinned expectations assume a specific findings profile. In the current template this tension is already resolved structurally: exact count/content pinning exists only inside the disposable `BEGIN/END payment fixture smoke positive control` block — a canary you delete as one unit when real source replaces the fixture (see the adoption milestone section in `MIGRATION_REVIEW.md`) — while the generic artifact verification lane asserts structural contract only (schema, roles, hashes, boundaries) and never finding counts. An optional advisory drift lane can surface count drift as a non-failing warning; consumer verification of real repositories should rely on that structural-plus-advisory shape rather than exact-count pinning, which suits only template fixtures whose source never changes.

**Baselined findings and SARIF uploads:** suppressed rows still appear in the uploaded SARIF results — baseline suppression never deletes evidence. At action pins that include the SARIF suppressions change, those rows carry a machine-readable `suppressions` array (`kind: external`, `status: accepted`, with baseline-adoption justification), verified end-to-end in the consumer pilot artifact ([mumei-audit-consumer-pilot#21](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/21)): both suppressed rows uploaded with the suppressions marker, so code scanning treats them as externally suppressed rather than open alerts. At earlier pins the rows uploaded with only `baselineState: unchanged` and no suppressions marker, which did not reduce Security tab noise. The remaining unverified link is display-level: automation credentials cannot read the code-scanning alerts API, so how suppressed alerts render in the Security tab still warrants the one-time human spot check after your first baseline adoption.

## Read findings before changing policy

In `audit.json`, step summary, SARIF, and annotations, distinguish:

- active findings that currently fail policy;
- suppressed findings already covered by committed baseline policy;
- baseline state/counts and whether suppression is behaving as expected;
- migration execution evidence, which is separate review handoff evidence.

For directory audits, top-level `next_steps` is only a triage summary: underspecified-intent rows are count-aggregated there, while the full subject detail remains in `file_results[].next_steps`. Do not write automation that depends on the number of top-level `next_steps` rows.

`generated-baseline.json` is refreshed output for review, not automatically adopted policy. If a human decides the suppressed fingerprints are acceptable repository policy, copy the reviewed content into `audit-baseline.json` through a reviewed change, following the [exact baseline adoption procedure](https://github.com/mumei-lang/mumei-demo/blob/main/docs/CI_REFERENCE.md#exact-baseline-adoption-after-a-first-run-exit-1) step by step. The baseline is repository CI policy, not evidence of correctness, and should be protected with CODEOWNERS in production.

Never print or commit secret values while triaging. The starter path is deterministic and does not require an LLM secret. Strict Actions allowlist behavior is environment-dependent; check the consumer organization's policy if provisioning or action resolution fails.

## Accepted noise: rows neither suppressible nor provable

Some audit rows are **accepted noise**: the detector is working correctly, but the host code structure sits outside what the contract vocabulary and guard inference can currently express, so the row can be neither proved away nor honestly suppressed as a defect. Classify these rows as tool limitations, not defects.

Triage procedure for a candidate row:

1. **Check whether the row is a true defect first.** Read the Z3 counterexample in the row and ask whether the modeled inputs are reachable in the host program. If they are reachable and the access really is unguarded, the row is defect evidence — handle it as a finding, not as noise.
2. **Check whether a guard structure exists but is outside the inference vocabulary.** If the host code does validate the access — through a relation the detector cannot yet express — the row is accepted noise. Typical out-of-vocabulary shapes: arithmetic relations between a validated count and a `maxsplit`/`maxsplit`-derived index, tuple-membership validation combined with later arithmetic, sentinel-returning searches whose result is used in ways Python slicing tolerates silently.

Worked example from the five-repository measurements: packaging's `parse_wheel_filename` validates `dashes = filename.count("-")` with `if dashes not in (4, 5): raise` and then indexes `filename.split("-", dashes - 2)`. The count/maxsplit arithmetic relation makes the indexed components present, so the row is not a defect — but expressing that relation requires non-linear arithmetic reasoning over string counts that the current guard inference does not model. It remains as accepted noise in the measurements.

Response options, in order of preference:

1. **Baseline adoption as reviewed noise** — legitimate when the review conclusion is recorded. Suppressing the row as repository policy is correct *if* each row's review rationale is preserved as provenance (which human reviewed it, why the host structure is safe, why it is out of vocabulary). Do not blanket-adopt rows into the baseline without per-row justification: unreviewed adoption hides exactly the defect rows the gate exists to catch, and the baseline is policy rather than evidence.
2. **Refactor the host code** into a contractible structure (for example an explicit length check on the split result) when the code is yours to change and the cost is low.
3. **Write a marker contract** describing the invariant explicitly where the specification path supports it.
4. **File a detector-extension request** when the shape is common in real code. Judge cost-effectiveness honestly: a narrow detector extension is worthwhile when the structure appears frequently in real source; a one-off complex structure is usually cheaper to carry as reviewed baseline noise. `parse_wheel_filename`'s tuple-membership plus maxsplit arithmetic was judged out of scope for narrow detector extension on those grounds.

## Baseline merge conflicts under parallel branches

`audit-baseline.json` conflicts are expected whenever two branches adopt findings in parallel: both sides append fingerprints to the same file, and git cannot merge the additions automatically. This is a normal cost of a committed policy file, not a malfunction.

Resolution procedure:

1. **Keep both sides' rows.** Union the fingerprint lists — every row either branch adopted was a reviewed policy decision, and dropping one side's rows silently un-suppresses findings that a reviewer already triaged. Do not resolve by taking one side wholesale.
2. **Regenerate instead of hand-editing when unsure.** The safe default after any conflict is to re-run the audit with `--write-baseline` on the merged result and compare: rows still produced by the audit stay, rows whose findings no longer exist are stale-removal candidates subject to the usual evidence check, and genuinely new rows surface for triage. Because `--write-baseline` regenerates the complete current fingerprint set, copying the reviewed regeneration over the conflicted file terminates the resolution in one step — the same mechanism as the hygiene refresh.
3. **Do not treat the conflict as a reason to bulk-delete.** A baseline rewritten without review is exactly the unreviewed-adoption failure mode the gate exists to prevent; the conflict resolution is itself a policy change and belongs in review.

Prevention, in order of effectiveness:

- **Sequence baseline-adopting PRs.** Adoption is a policy decision; merging adoptions one at a time avoids the conflict entirely. When parallel work is unavoidable, rebase the second adoption onto the first and let the author re-review rather than resolving blind at merge time.
- **CODEOWNERS on the baseline** (already recommended for production) naturally serializes adoption review, because the same owners see both PRs.
- **Keep adoption commits small and separate** from feature work, so the conflict surface is a reviewable one-purpose diff rather than an interleaved change.

## SARIF and annotations

The template enables SARIF upload to code scanning (`upload-sarif: true` with the `security-events: write` permission). The upload is an information lane only: it never gates and does not change the audit exit-code policy. Measured consumer-pilot behavior: suppressed findings upload as `baselineState: unchanged` and do not surface as new PR alerts or annotations. The rendered step summary and the SARIF file inside the evidence artifact remain available either way. Private repositories need GitHub Advanced Security for code scanning; there set `upload-sarif: false` and drop the permission.

When comparing SARIF against `audit.json`, note that they use different vocabulary for the same rows: `audit.json` marks a suppressed finding with `baseline: suppressed`, while SARIF renders that same row as `baselineState: unchanged` (and a `baseline: new` row as `baselineState: new`). The mapping is one-to-one, but the literal word `suppressed` never appears in SARIF, so `unchanged` rows are easy to misread as merely pre-existing rather than suppressed-by-policy. When in doubt, confirm suppression in `audit.json` and use SARIF for location and message cross-checking.

## Migration and post-adoption lanes

Migration execution candidates are human review evidence. Do not treat `blocked` or `ready_for_human_review` as permission to merge or adopt generated code; follow [`MIGRATION_REVIEW.md`](MIGRATION_REVIEW.md). If `evidence_blockers` contains `generated skeleton types do not faithfully represent host types:`, inspect the unrepresentable or unannotated host parameter/return types and manually design the contract/type mapping before any adoption. In the deterministic no-LLM starter configuration, a `heal completed with errors` blocker is the expected outcome — the heal loop has no LLM backend — not an environmental malfunction or a provisioning failure, and it does not change the artifact's review-evidence role. Only investigate it as an environment signal when the run was intended to be LLM-backed.

`verify-adopted-mm`, when the optional post-adoption workflow is retained, means only fresh `.mm` verification plus host-source hash drift checking. It is not audit triage, host semantic-equivalence proof, broad proof correctness, or a contract-vacuity judgment. Keep migration review, audit finding triage, and post-adoption specification operation as separate responsibilities.
