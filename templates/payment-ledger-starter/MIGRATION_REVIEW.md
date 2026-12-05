# Migration review runbook

**A generated migration artifact is review evidence, not adoption permission.** `blocked` and `ready_for_human_review` candidates both require human judgment and must not be merged or treated as approved generated code automatically. Neither state proves that the host-language implementation is semantically equivalent to a generated or edited `.mm` specification. Contract vacuity is a separate question: even a verified `.mm` can be too weak to represent the intended behavior.

This runbook is the single path from audit artifact review to a repository-owned trusted `.mm` input and optional post-adoption verification. It is a template operational document, not a product schema, API, proof certificate policy, or artifact-acceptance rule.

## 0. Read the migration-recommendation gate first

[`migration-recommendation-gate.json`](migration-recommendation-gate.json) records the current recommendation tier derived from the mumei-demo measurement rounds on a planted-defect corpus: `T-alloc` (allocation of human review effort to generated candidates is warranted), `T-caution` (review generated candidates with heightened skepticism), or `T-manual` (treat generation as a drafting aid only). The tier is a recommendation taxonomy only — it is never correctness, approval, defect-detection, or semantic-equivalence evidence, it does not predict generation quality on any specific codebase, and **no tier relaxes any review step in this runbook**. Human review remains mandatory under every tier; even `T-alloc` means only that measured evidence supports spending review effort on generated candidates, not that any candidate is trustworthy.

The gate instance is a hand-written judgment artifact pinned to specific measurement rounds by digest. It is superseded as a whole when new evidence rounds close — never edited in place. If the instance you are reading cites rounds you do not recognize, or its tier surprises you, treat that as a prompt to read the referenced measurement evidence, not as a reason to skip review.

## 1. Confirm the evidence artifact before reviewing content

Start from the downloaded `mumei-audit-evidence` artifact after the `verify-downloaded-evidence` job or an equivalent offline verifier run has passed. Artifact verification is a corruption/consistency check; it does not make the migration correct.

### The machine-verified / human-judgment partition

Review effort is bounded only if you do not redo by hand what the artifact verifier already checks mechanically. The verifier (`verify_audit_evidence_artifact.py`, fetched at the action-reported revision) fails closed on all of the following — **do not re-verify these by hand; verify the verifier ran and read its verdict**:

- artifact structure: required files present, non-empty, regular (no symlink substitution), including hidden companion files, with the companion file count verified unchanged across the upload/download round trip;
- report schema conformance: `audit.json` required keys and role non-conflation, SARIF version 2.1.0, baseline schema version, migration execution schema exactly `mumei.migration-execution/v1`;
- count consistency: per-state candidate counts recomputed from the candidate list must match both `summary` and `status.json` exactly, and `review_required` must be consistent with the candidate states;
- evidence boundary presence: the host semantic-equivalence boundary strings must be present in both the execution artifact and status — their absence is a verifier failure, not a detail to notice by reading;
- provenance markers: auto-migrate provenance (`added`/`requested`), timing monotonicity, absence of unsupported-CLI markers, zero operational-error candidates in a successful run;
- per-candidate generated `.mm` validated-artifact claims, and — when the strict options are enabled — proof-certificate/source correspondence and independent Z3 re-verification of generated `.mm` files.

If the job or your offline run did not pass, stop here: unverified evidence is not reviewable evidence. If it passed, the remaining work in this runbook is exactly the part no machine verdict exists for or ever can:

- whether each contract represents the host function's intent (section 3);
- how blockers should be resolved, including type-mapping design (sections 2–3);
- adopt/edit/reject/defer dispositions and their rationale (sections 2, 5, 7);
- whether suppression, abandonment, or reversal decisions are acceptable product policy (section 7).

Neither list substitutes for the other in either direction: machine verification never covers intent, and human reading never adds anything to a digest chain the verifier already checked. When recording provenance hashes for copied companion files, recompute them mechanically (`sha256sum`) as an authoring step — that recording is not a re-verification of the artifact, which the verifier already completed.

Review these entries together:

- `migration-execution/migration_execution.json` for candidate state, generated artifact claims, provenance, and blockers;
- `migration-execution/status.json` for count consistency and `review_required`;
- copied files under `migration-execution/generated-artifacts/` for the actual generated `.mm` and companion evidence.

Paths inside `migration_execution.json` are runner/workspace provenance, not portable links in the downloaded artifact.

## 1.5. Generate the risk-ordered review queue before reading candidates

Review effort is bounded only if the queue is ordered before time is spent.
Generate the ordering aid mechanically:

```
python3 scripts/generate_migration_review_queue.py \
  --execution migration-execution/migration_execution.json \
  --output-json review-queue.json --output-md review-queue.md
```

The queue implements the workload-bounding design of
`docs/analysis/2026-12-05-migration-review-workload.md` (B2/B3):

- **risk ordering** (B3): blockers present (manual-design cost) first, then
  substantive contract shapes, then vacuity-shaped heuristics (batchable
  defer candidates), then operational errors (never reviewable intent). The
  ordering is heuristic metadata ordering — prioritization only, never
  workload reduction and never a correctness signal. Under time pressure,
  bounded-effort review degrades gracefully instead of randomly.
- **clause-delta views** (B2): requires/ensures are split into top-level
  conjuncts mechanically and diffed between the extracted baseline contract
  and the final generated contract, because the observed failure mode is
  clause-level addition (out-of-contract invention). The delta is an
  ordering aid, never a replacement: the full clause text is always carried
  verbatim in the queue output, and when conjunct parsing fails the entry
  falls back to full-text review with the fallback recorded, never hidden.

Reviewing in queue order is a convenience, not a permission: every candidate
still passes through sections 2–7 independently.

## 2. Classify every candidate

For each candidate, record one of: reject, defer, adopt with edits, or adopt unchanged only after explicit review. `ready_for_human_review` is only a review queue. `blocked` means the evidence has explicit gaps; it is not a failure class that can be bypassed by copying the generated file.

Check at least:

- candidate `function_name`, `execution_state`, `evidence_blockers`, and `review_required`;
- whether any blocker begins `generated skeleton types do not faithfully represent host types:`. That blocker means at least one host parameter or return type is unannotated or cannot be represented faithfully in the generated skeleton; inspect the host signature and design the contract/type mapping manually before adoption;
- generated `.mm` origin and contract provenance;
- whether healing changed only presentation or changed contract clauses;
- whether generated `.mm`, proof-certificate, SARIF, heal, or behavioral diagnostic companion evidence exists and what role each artifact plays;
- whether `operational_error` is zero. Operational errors are action/consumer-policy failures, not reviewable migration intent.

If there are zero candidates, there is nothing to adopt. Zero candidates is neither proof success nor proof failure. If there are multiple candidates, review them independently; do not let one reviewed candidate imply review of the others.

## 3. Review the contract against host intent

Use the host source, tests, payment-domain invariants, and the generated draft as inputs. The generated draft is not authoritative. Review at least:

- what the host function is intended to mean, including undocumented caller expectations;
- the intended input domain and whether it belongs in `requires`, runtime validation, or host-side rejection;
- return-value bounds and whether each `ensures` clause expresses a real requirement;
- exceptions, division by zero, overflow, integer truncation, rounding, and negative/zero/boundary values;
- mutation, I/O, clock/random dependence, global state, and other side effects;
- whether `requires: true`, weak `ensures`, or trusted atoms make the specification vacuous or too weak;
- whether the host implementation should change, whether the specification should record existing intent, or whether migration should be deferred.

Do not use the generated contract as evidence that the host implementation already satisfies that contract. Host semantic equivalence remains unproved. If the intended behavior differs from current host behavior, record that as a product/code review decision rather than hiding it in the `.mm` file.

### Worked example: resolving a type-fidelity blocker

The guidance above says to design the contract/type mapping manually, but the type-fidelity blocker never fires on the fully annotated payment fixture, so this section walks one concrete measured case. The example below was run at mumei-agent pin `7f9f9be9c4f79b0cfe31b68d9a3e01f26b8e131f` with the deterministic no-LLM audit; the blocker strings and skeletons quoted are the actual generated output, not paraphrases.

Given this host source:

```python
from collections.abc import Mapping


def split_share(total_cents: int, wallet_count) -> int:
    return total_cents // wallet_count


def rate_for(rates: Mapping[str, int], key: str) -> int:
    return rates[key]
```

the migration execution artifact contains two blocked candidates:

```text
split_share: evidence_blockers = [
  "heal completed with errors",
  "generated skeleton types do not faithfully represent host types: unannotated parameters [wallet_count]"
]
rate_for: evidence_blockers = [
  "heal completed with errors",
  "generated skeleton has weak true/true contracts",
  "generated skeleton types do not faithfully represent host types: unrepresentable parameter types [rates]"
]
```

The blocker text after the colon names the exact parameters or returns at fault, so the first step is mechanical: read the bracketed list and map each name back to the host signature. Here `wallet_count` is unannotated and `rates` is annotated `Mapping[str, int]`.

The second step is understanding what the skeleton did with them, because it is not nothing:

```text
atom split_share(total_cents: i64, wallet_count: i64) -> i64 {
    requires: wallet_count != 0;
    ensures: true;
    body: {
        0
    }
}

atom rate_for(rates: i64, key: string) -> i64 {
    requires: true;
    ensures: true;
    body: {
        0
    }
}
```

In both cases the generator fell back to `i64`. For `wallet_count` that guess happens to be plausible — the function divides by it, so an integer typing is consistent with usage, and the nonzero precondition was even inferred correctly — but nothing validated the guess, and for `rates` the fallback is plainly wrong: a `Mapping` is not an integer, and an `i64`-typed `rates` makes the generated contract meaningless as a description of the host function. Treat the fallback type as an unreviewed placeholder in every case, never as evidence of the host type.

The third step is separating the two cases, because they mean different things:

- **Unannotated (`wallet_count`) is honest information absence.** The host author simply never wrote the type down. That is not a defect in the host code or in the tool; it is missing information a human can usually supply from intent. Here the reviewer can decide `wallet_count` is an integer count of wallets, and — because counts of recipients must be positive, not merely nonzero — strengthen the inferred `!= 0` into the intended domain: `requires: wallet_count > 0` (or record deliberate acceptance of zero/negative counts if that is the actual intent). The resolution is supplying the missing information.
- **Unrepresentable (`rates: Mapping[str, int]`) is a correct tool boundary.** There is no faithful mumei type for an arbitrary string-keyed mapping, so no amount of annotation fixes it. The honest options are design decisions, not transcription: model the lookup as an abstract environment with explicit assumptions about key presence, contract only the aspects the host contract actually needs (for example "the caller guarantees `key in rates`" as a precondition and treat the result as an uninterpreted integer), narrow the host API to a representable shape, or defer migration of this function and record why. Writing `rates: i64` through unchanged would be silently adopting a contract that says nothing about the real function.

The fourth step is strengthening the draft or writing the replacement `.mm` exactly as sections 3-5 describe, with one addition: when a parameter was unrepresentable, the adopted contract should make the modeling choice explicit in a comment or review note — future reviewers must be able to tell whether `key in rates` style preconditions are host facts or deliberate modeling assumptions.

The fifth step is reflecting the resolution in the adoption record. In `.mumei/migration-adoption.json`, keep the type-fidelity blocker string in `reviewed_blockers` verbatim — it is provenance of what the generated evidence lacked — and let the `resolution` text state which parameters were unannotated versus unrepresentable and what the reviewer decided for each, for example: "reviewer supplied the missing integer type and positive-count precondition for `wallet_count`; `rates` is an unrepresentable Mapping, so the adopted contract models lookup success as a caller precondition and treats the value as an uninterpreted integer; no host semantic equivalence is claimed". A future pin-upgrade review (see the tool-evolution drift section below) can then tell whether a regenerated skeleton still has the same gaps or whether extraction improvements changed what needs manual design.

## 4. Create the repository-owned `.mm` input

Create or edit a file under the repository-owned `mumei/` tree only after the review decision. Do not copy a weak blocked artifact unchanged just to make CI pass. In this template, the reviewed example is `mumei/payment/split_cents.mm`; real repositories choose their own module layout and file names.

The adopted file is a new trusted-input/specification revision. Review it like source code. At minimum, run fresh verification with the pinned mumei toolchain before adoption:

```bash
"$HOME/.mumei/bin/mumei" verify mumei/payment/split_cents.mm --json --report-dir "$(mktemp -d)"
```

Fresh verification is `.mm` contract evidence only. It is not host semantic-equivalence proof. Contract vacuity and domain completeness still require human or repository-policy review.

## 5. Record adoption metadata in the manifest

The template uses `.mumei/migration-adoption.json` with the explicitly repo-local schema name `example.consumer-migration-adoption/v0`. It is an example format for this starter, not a stable product schema.

Record one entry per adopted function/candidate:

- host path, language, and `sha256_at_adoption`;
- function name;
- generated `.mm` hash as provenance;
- execution state and reviewed blockers;
- review decision and resolution;
- adopted `.mm` path and initial adoption hash;
- certificate policy if certificates are deliberately introduced.

Example hash calculation from a consumer repository root after downloading the evidence artifact into `evidence/` and writing the reviewed `.mm`:

```bash
# Adjust file names for your repository and candidate.
sha256sum \
  src/payment_ledger.py \
  evidence/migration-execution/generated-artifacts/split_cents-*.mm \
  mumei/payment/split_cents.mm
```

The generated hash is provenance for the reviewed draft. The adopted hash is the initial snapshot of the repository-owned input. They may intentionally differ because a reviewer strengthened or rewrote the draft; that difference is not semantic-equivalence evidence. Later `.mm` edits are new trusted-input revisions: review the contract diff, run fresh verification again, and update metadata only through review.

## 6. Enable or adapt post-adoption verification

After adoption, keep `.github/workflows/mumei-post-adoption.yml` only if the repository is using that operating model. Adapt the verified `.mm` path when the repository layout differs. The workflow freshly verifies the adopted `.mm` and checks host-source hash drift against the manifest.

A host hash mismatch is migration-provenance drift, not proof failure. Re-audit the host source, review any regenerated candidate, decide whether the adopted specification still represents intent, and update the manifest deliberately. With multiple candidates, keep one manifest entry per function/candidate and verify the `.mm` file or import-closure module containing it. With zero adopted candidates, an empty manifest entry list is acceptable only as an explicit repository state; it is not proof success or failure.

### Deleting the fixture smoke step is an adoption milestone

The workflow's `BEGIN/END payment fixture smoke positive control` block is a canary for the template's fixed fixture — it asserts exact candidate counts, the `split_cents` function name, and its blocked state. It is not evidence-integrity verification (the generic artifact verification step above it is) and it cannot survive contact with real source: any legitimate change you make — fixing a defect, adding code, adopting candidates — breaks its pinned assertions. Delete the whole marked block as one unit when you replace the fixture with real source; this deletion is the moment the verify lane becomes yours. Until then, the lane verifies the template's fixture, not your code. If the step fails before you expected to delete it, read its decode message: the failure means the fixture changed, not that evidence integrity is broken. After deletion, the generic verifier still fails closed on zero candidates by default — add `--allow-zero-candidates` explicitly if zero candidates is acceptable repository policy.

### When to activate the verify lane: staged adoption criteria

The verify lane is not day-one infrastructure. Activate it in stages, each with a concrete trigger:

1. **Audit lane stable first.** Do not enable post-adoption verification while baseline operations are still churning — a consumer still learning audit triage cannot usefully interpret verify-lane failures, and a red verify lane on top of an unstable audit lane trains the team to ignore red. Trigger: baseline adoption is running as a routine operation.
2. **First adoption is the activation point.** With zero adopted candidates the verify lane checks nothing meaningful — an empty manifest is an explicit repository state, not a verification result. The lane earns its cost from the first adopted `.mm` onward.
3. **Confirm lane independence before relying on it.** The verify lane must be able to fail independently of the audit lane — they are separate jobs reading different evidence. Observed in practice: in [mumei-audit-consumer-pilot#17](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/17) (fault-injection probe) the audit lane failed with exit 2 *and* the verify lanes cascaded red for downstream reasons — lane independence means distinct failure causes, and a simultaneous red does not imply independence is broken, but you should know which lane is the root before triaging. Bottom-up reading order applies: audit job first.

When the verify lane fails, decode what kind of failure it is before acting:

- **Host hash drift**: the host source changed after adoption. This is migration-provenance drift, not proof failure — observed live in pilot#17, where a modified `payment_ledger.py` correctly failed `verify-adopted-mm` on hash mismatch. Response: re-audit, review, decide whether the adopted spec still represents intent, update the manifest deliberately.
- **Spec drift** (pin upgrade changing generated evidence): see the tool-evolution drift section below — a re-review trigger, not a defect.
- **Evidence integrity failure** in the download-verification lane (`verify-downloaded-evidence`): the artifact is missing required files or fails its structural contract. In [mumei-audit-consumer-pilot#10](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/10) a deliberately tampered artifact was correctly rejected; in pilot#17 the same lane failed because an exit-2 audit left the artifact incomplete. Decode before acting: tampering and upstream operational failure share this lane but have opposite responses — investigate provenance for the first, fix the audit run for the second.
- **Verification regression**: the adopted `.mm` itself no longer verifies at the current toolchain. This is the serious case — either the pin upgrade changed verifier semantics (treat as a re-review of the adoption decision) or the `.mm` was edited outside the adoption process (treat as a process violation).

**Partial adoption is the realistic path.** Do not adopt every migration candidate at once. Adopt high-risk functions first — the ones where a contract violation is expensive — and let the verify lane cover exactly those. Each additional adoption is its own review cycle with its own manifest entry; the lane scales with adoption coverage rather than requiring all-or-nothing commitment.

### Tool-evolution drift on pin upgrades

Host-source drift is not the only drift axis. Upgrading the pinned mumei-agent action can change the generated migration evidence itself — extraction and contract-inference improvements alter the generated `.mm` hash, resolve or add evidence blockers, or add inferred contract clauses (for example a generated `requires` clause that did not exist at the previous pin). When that happens, the manifest's recorded `generated_mm_sha256`, `reviewed_blockers`, and `resolution` text become stale provenance even though the host source never changed.

On every action pin upgrade, first check the upstream diff scope — it can make the re-review unnecessary. Run `git diff <old-pin>..<new-pin> -- agent/ .github/actions/` in a `mumei-agent` checkout and look at what changed:

- If the executable logic is **unchanged** — the diff touches only action YAML structure with unmodified `run:` blocks, input definitions, `uses:` pins, workflow files, docs, or tests, and no Python under `agent/` or `.github/actions/` — then findings, migration evidence, skeleton hashes, and baseline fingerprints cannot drift, because byte-identical code produces byte-identical output. Skip the regeneration steps below, record the diff-scope verification in the pin-upgrade change itself, and finish with a pin-only diff. This was validated in practice in [mumei-audit-consumer-pilot#14](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/14), where the two-line upload-sarif version migration completed as a pin-only diff.
- If **any** line of Python under `agent/` or `.github/actions/` changed — including the artifact-verification scripts, which execute in CI and shape evidence validation — the diff-scope shortcut does not apply. Treat the migration evidence as needing re-review:

1. Regenerate the evidence at the new pin and compare it against the manifest's recorded provenance: generated `.mm` hash, blocker list, and inferred contract clauses. Run the regeneration audit inside the consumer repository checkout against the canonical repository-relative path — audit fingerprints and path-keyed evidence rows are keyed on the repository-relative path, so auditing a copy elsewhere produces false drift (see the pin-upgrade baseline review note in `docs/CI_REFERENCE.md`).
2. If nothing changed, no manifest update is needed; record the review decision in the pin-upgrade change itself.
3. If the evidence changed, review the new draft as if it were a new candidate — the old review does not transfer automatically. Update the manifest only from the reviewed regenerated evidence, including revised `resolution` text when the reviewer's strengthening rationale no longer matches what the draft already contains.

The responsibility boundary is asymmetric by design. The template in `mumei-demo` follows the pinned action: its example manifest is expected to be current at the template's own pin. A consumer repository's copy is repo-owned and never updates itself when the template changes; the consumer must review and refresh it in their own repository as part of their pin-upgrade review. A consumer manifest that still cites an older pin's generated hash is not necessarily wrong as history, but presenting it as current provenance is a documentation drift that reviewers should correct during the pin-upgrade review rather than leave to accumulate.

Certificates are not committed by default in this template. If a repository deliberately adopts certificate distribution, treat certificate generation, refresh, review, and CODEOWNERS protection as separate policy. `mumei verify-cert --strict` checks certificate/source correspondence; it is not a fresh Z3 re-proof and not host semantic-equivalence proof.

## 6.5. Log reviewer time as first-class friction data (B5)

No reviewer-minutes measurement exists anywhere in this program; every
workload model is byte volumes only. When you execute this runbook, record
minutes per section and per candidate class (blocker resolution, substantive
review, batch defer) as friction data — even coarse self-reported numbers.
Until such measurement exists, any minute-denominated workload claim is an
overclaim, and your recording is the measurement that ends that.

## 7. Rejection, abandonment, and partial adoption paths

The happy path is not the only honest outcome. This section documents what happens when review rejects candidates, when adoption is abandoned partway, and when a baseline decision turns out to hide a real defect. None of these states is a machinery failure, and none of them is evidence about proof correctness in either direction.

### Rejecting a candidate is a terminal disposition, not a failure

A reviewed candidate may be rejected for any reason: the contract cannot represent host intent, the type mapping is unfaithful, the behavioral risk does not justify adoption cost, or the reviewer simply cannot establish confidence. Record the rejection explicitly in your review record with the reason. A rejected candidate's generated `.mm` is never adopted, never copied into the repository as "reference material" (an unreviewed `.mm` in the tree reads as trusted input to the next reviewer), and never partially merged. Rejection is not a defect in the audit or the generation machinery — blocked candidates carrying type-fidelity blockers are *expected* to be rejected in many repositories, and a 100% rejection rate is a coherent outcome, not a broken pipeline.

Re-generation is not a review loop. Re-running the audit on unchanged source with the expectation of a better candidate is not a valid review strategy: the machinery is deterministic at a fixed pin, and a regenerated identical draft carries no new evidence. Re-generation becomes meaningful only when something material changed — host source edited in response to review findings, or an action pin upgrade whose diff scope touches executable logic (see the tool-evolution drift section). In both cases the regenerated candidate is a *new* candidate: prior review does not transfer, and the new draft is reviewed as if first seen.

### Abandoning mid-migration is a coherent repository state

Partial adoption is the realistic path (see section 6), which means intermediate states are the normal ones. If you stop migrating — temporarily or permanently — the repository is coherent exactly when:

- every adopted `.mm` in the tree has a complete manifest entry with matching hashes;
- no generated-but-unreviewed `.mm` files remain in the tree (delete them; they are regenerable from evidence, and their presence implies a review status they do not have);
- candidates never reviewed remain unreviewed — there is no expiration or implicit rejection, and no implicit approval either. An unreviewed candidate is simply nothing: not adopted, not rejected, not evidence;
- the verify lane, if active, covers exactly the adopted set — a smaller adopted set means a smaller lane, never a broken one.

Abandonment costs nothing mechanically. There is no teardown step: the audit lane can be disabled by removing the workflow, the verify lane likewise, and the manifest records history rather than live obligations. What abandonment does not do: it does not invalidate previously adopted `.mm` files (they remain whatever review made them, for better or worse), and it does not produce any evidence about the unmigrated remainder. "We migrated 2 of 14 candidates and stopped" is a complete honest description — never round it up to "migration complete" or down to "migration failed".

### When a baseline adoption hides a real defect

Baseline suppression is CI policy, not evidence — a fingerprint in `audit-baseline.json` suppresses the finding row regardless of whether the underlying code is defective. If you later determine an adopted suppression hid a real defect (code review, incident, or a re-audit with a stronger pin surfacing the same finding differently):

1. Fix the defect or accept it as a documented product decision — the baseline entry is never the fix.
2. Remove the fingerprint from `audit-baseline.json` in the same change; a suppression with no matching finding is stale policy and the next `--write-baseline` refresh will drop it anyway, but explicit removal records intent.
3. Record the reversal in the review record: what was suppressed, when, why the suppression was wrong, and what changed. The reversal is a governance event, not an admission that the audit machinery failed — the machinery reported the finding faithfully; the suppression was a human policy decision.
4. Re-review any other suppressions adopted in the same batch or by the same rationale — a wrong suppression is evidence about the review process that produced it, not just about one fingerprint.

### What machines re-verify and what they never can

The machine-verified / human-judgment partition of section 1 applies here unchanged: artifact integrity, digest chains, manifest hash correspondence, and verification reruns are mechanically checkable — do not re-verify them by hand; verify the verifier ran and read its verdict. Human judgment is required exactly where no machine verdict exists or ever can: whether the contract represents host intent, whether rejection is warranted, whether abandonment is acceptable product policy, and whether a suppression reversal implies process change. Neither list substitutes for the other in either direction.

## 8. Protect the human decision boundary

Before production use, protect with CODEOWNERS or equivalent review rules:

- `.mumei/migration-adoption.json`;
- adopted `.mm` files;
- audit baseline/policy files;
- any deliberately committed certificates.

The migration review is complete only when every candidate has an explicit disposition, accepted `.mm` inputs are freshly verified, manifest hashes match the reviewed files, drift handling is understood, and the evidence boundary is documented in the repository's own review record.
