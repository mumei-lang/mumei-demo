# Migration review runbook

**A generated migration artifact is review evidence, not adoption permission.** `blocked` and `ready_for_human_review` candidates both require human judgment and must not be merged or treated as approved generated code automatically. Neither state proves that the host-language implementation is semantically equivalent to a generated or edited `.mm` specification. Contract vacuity is a separate question: even a verified `.mm` can be too weak to represent the intended behavior.

This runbook is the single path from audit artifact review to a repository-owned trusted `.mm` input and optional post-adoption verification. It is a template operational document, not a product schema, API, proof certificate policy, or artifact-acceptance rule.

## 1. Confirm the evidence artifact before reviewing content

Start from the downloaded `mumei-audit-evidence` artifact after the `verify-downloaded-evidence` job or an equivalent offline verifier run has passed. Artifact verification is a corruption/consistency check; it does not make the migration correct.

Review these entries together:

- `migration-execution/migration_execution.json` for candidate state, generated artifact claims, provenance, and blockers;
- `migration-execution/status.json` for count consistency and `review_required`;
- copied files under `migration-execution/generated-artifacts/` for the actual generated `.mm` and companion evidence.

Paths inside `migration_execution.json` are runner/workspace provenance, not portable links in the downloaded artifact. Recompute hashes from copied companion files when recording provenance.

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

### Tool-evolution drift on pin upgrades

Host-source drift is not the only drift axis. Upgrading the pinned mumei-agent action can change the generated migration evidence itself — extraction and contract-inference improvements alter the generated `.mm` hash, resolve or add evidence blockers, or add inferred contract clauses (for example a generated `requires` clause that did not exist at the previous pin). When that happens, the manifest's recorded `generated_mm_sha256`, `reviewed_blockers`, and `resolution` text become stale provenance even though the host source never changed.

On every action pin upgrade, treat the migration evidence as needing re-review:

1. Regenerate the evidence at the new pin and compare it against the manifest's recorded provenance: generated `.mm` hash, blocker list, and inferred contract clauses.
2. If nothing changed, no manifest update is needed; record the review decision in the pin-upgrade change itself.
3. If the evidence changed, review the new draft as if it were a new candidate — the old review does not transfer automatically. Update the manifest only from the reviewed regenerated evidence, including revised `resolution` text when the reviewer's strengthening rationale no longer matches what the draft already contains.

The responsibility boundary is asymmetric by design. The template in `mumei-demo` follows the pinned action: its example manifest is expected to be current at the template's own pin. A consumer repository's copy is repo-owned and never updates itself when the template changes; the consumer must review and refresh it in their own repository as part of their pin-upgrade review. A consumer manifest that still cites an older pin's generated hash is not necessarily wrong as history, but presenting it as current provenance is a documentation drift that reviewers should correct during the pin-upgrade review rather than leave to accumulate.

Certificates are not committed by default in this template. If a repository deliberately adopts certificate distribution, treat certificate generation, refresh, review, and CODEOWNERS protection as separate policy. `mumei verify-cert --strict` checks certificate/source correspondence; it is not a fresh Z3 re-proof and not host semantic-equivalence proof.

## 7. Protect the human decision boundary

Before production use, protect with CODEOWNERS or equivalent review rules:

- `.mumei/migration-adoption.json`;
- adopted `.mm` files;
- audit baseline/policy files;
- any deliberately committed certificates.

The migration review is complete only when every candidate has an explicit disposition, accepted `.mm` inputs are freshly verified, manifest hashes match the reviewed files, drift handling is understood, and the evidence boundary is documented in the repository's own review record.
