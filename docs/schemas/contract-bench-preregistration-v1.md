# contract-bench-preregistration v1

Schema id: `mumei-demo.contract-bench-preregistration/v1`

Pre-registration document schema for additional contract-benchmark measurements.
This is machinery and template only: the schema describes what must be fixed
before measurement execution. It does not execute anything, does not select
positive-control targets, and no measurement has been run against it.

## State machine

- `template` — cohort content-pinned, hypothesis and harness pins may be empty/null.
  `created_at_utc` must be null.
- `frozen` — all pins filled; `created_at_utc` must be a real ISO-UTC calendar
  timestamp. After freezing, the document bytes are immutable; corrections happen
  only through a transparent pre-execution amendment recorded outside the frozen
  document.

## Machine-checked invariants (validator-enforced, strict fail-closed)

- strict JSON: duplicate object keys and non-finite constants are rejected
- exact key sets at every level (root, hypothesis, cohort, entries, arms,
  intervention, harness_pins, execution_rules, artifact_closure, boundary,
  amendment_rules)
- cohort content-hash pinning: entries are the recursive file listing of the
  corpus directory, strictly sorted by POSIX relpath, each pinned by
  relpath/bytes/sha256; `corpus_digest` is the sha256 of the canonical entry
  list; the validator always rescans the committed corpus at
  `<repo_root>/<corpus_relpath>` and any content/membership drift fails
  validation; symlinks and unsafe relpaths are rejected at every path
  component including corpus-root ancestors
- arms: at least two, exactly one `control`, unique non-empty `arm_id` values;
  intervention artifact relpath/digest are null together or both present with
  the digest verified against the pinned file; frozen treatment arms require a
  pinned artifact
- operational failure vs measurement outcome separation: both vocabularies are
  fixed module constants and must match exactly; they are disjoint;
  `not_measured` is a measurement outcome state, never an operational failure
- whole-round retry ceiling: `whole_round_retry_max` is an int in `[0, 1]`;
  the terminal state after the retry budget is exactly `not_measured`
- `reclassification_prohibited` and `outcome_extension_prohibited` must be true:
  no reclassifying observed outcomes, no extending rounds after seeing outcomes
- correctness/adequacy non-promotion boundary: `non_promotion_statements` must
  be exactly the fixed statement list; `provider_determinism_assumed` must be
  false; the human-adjudication rule text must match exactly
  (`pending_independent_human` is never machine-substituted)
- artifact closure: vendoring rule exact text, preflight probe required, digest
  pin table required with pin fields exactly `[path, bytes, sha256]`, capture
  state attribution required
- amendment rules: pre-execution only, outcome-independent, frozen bytes immutable
- harness pins in frozen state: commit hex40, verifier binary sha256 hex64,
  non-empty model/endpoint/z3/mumei versions, temperature a number in `[0, 2]`;
  the API key rule records presence only — a key value in any artifact is a
  violation of repository secret rules and this schema carries no field for it

## Boundary

This schema does not establish detection quality, correctness, adequacy,
production acceptance or any measurement result. It exists so that a future
measurement's protocol is fixed before execution and machine-verifiable.

## Input-bytes closure (machine-enforced)

- `cohort.corpus_relpath` is a mandatory repo-relative POSIX path; the validator
  always rescans `<repo_root>/<corpus_relpath>` and compares the live bytes
  against the pinned entries — corpus drift detection is never optional.
- Closed input means committed bytes: the validator cross-checks
  `git ls-files` under the corpus relpath against the pinned entry set and
  rejects uncommitted or untracked corpus content. Byte equality alone does
  not satisfy closure.
- Corpus trees under `tests/fixtures/` are rejected: test fixtures are never
  a measurement corpus.
- Symlinks are rejected at every path component — corpus root, intermediate
  directories, entries, and intervention artifact path components — and the
  realpath of every intervention artifact must be contained in the repository
  root.
- The frozen endpoint must be an absolute URL with scheme and host; userinfo,
  query and fragment components are always rejected because they can carry
  credentials.

## Freeze machinery (`freeze` subcommand)

The freeze transition is mechanical, not operator-typed:

- the base commit pin is `git rev-parse HEAD` at freeze time — the commit
  *before* the pre-registration document is committed. The document cannot
  contain the hash of a commit that already contains the document
  (non-fixed-point); the CLI layer verifies the document path is absent from
  the base commit tree.
- freeze refuses to run with a dirty working tree outside the pre-registration
  document path itself, so the base commit pin captures the real harness state.
- the verifier binary digest is rehashed from the binary bytes; intervention
  artifact digests are rehashed from the pinned files; the timestamp is the
  current UTC second.
- self-sealing: the frozen document must pass full strict validation at freeze
  time or the freeze is void.
- a freeze receipt (`mumei-demo.contract-bench-prereg-freeze-receipt/v1`) is
  issued with the frozen document digest, the base commit, the validator script
  digest and the corpus digest.

## Amendment chain (`mumei-demo.contract-bench-prereg-amendment/v1`)

Corrections after freezing happen only through additive amendment artifacts;
the frozen document bytes never change. Machine-checked chain invariants:

- `amendment_index` consecutive from 0; `parent_chain_sha256` chains to the
  frozen document digest for index 0 and to the previous amendment file digest
  afterwards — a post-freeze edit of the frozen bytes breaks the chain tip.
- `amended_fields` must enumerate exactly the JSON paths that differ between
  the previous effective document and the amended effective document — no
  more, no less (`verify-chain` recomputes the diff).
- timestamps are monotonically non-decreasing across the chain.
- measurement outcome and operational failure vocabulary must not appear
  anywhere in the amendment outside the exact-text outcome-independence
  declaration field.
- the outcome-independence statement is fixed exact text.

## Execution binding (`mumei-demo.contract-bench-execution-binding/v1`)

A future measurement execution binds itself to the protocol with an execution
binding manifest. Machine-checked: the frozen digest is rehashed from the
actual frozen bytes (never trusted declaratively), the frozen document itself
must pass full strict validation, the amendment chain digests must match the
amendment file bytes exactly and in order, the chain must be rooted at the
frozen digest (unrelated or reordered amendment files fail), every amendment
timestamp must precede `execution_start_utc`, `evidence_commit` must be a real
commit ancestor of HEAD, pre-execution protocol artifacts (frozen document, amendments, effective
documents) must be raw-byte-identical in the evidence commit tree to the
verified bytes (`git show <commit>:<path>` raw comparison — no
canonicalization or field exceptions). Protocol artifacts outside the
repository root fail closed rather than skipping the tree comparison. The
binding document itself is never tree-compared — it cannot contain the hash
of the commit that contains it — and is instead verified committed and clean
at HEAD with raw byte equality (`git show HEAD:<path>`). The binding pins the
freeze receipt digest (`freeze_receipt_sha256`), and `--effective-docs` are
mandatory whenever amendments are verified on the binding path: without them
the executor's final protocol binding is unknown. Frozen
`created_at_utc` must precede `execution_start_utc` whether or not the chain
has amendments.

Additional chain invariants: amendment timestamps must not predate the freeze
timestamp; the document state must remain frozen across the chain;
`schema`/`measurement_id`/`state`/`created_at_utc` are immutable — an
amendment touching them fails closed. `--effective-docs` are mandatory
whenever amendments are verified: without them the amended_fields/diff
binding cannot be checked and verification would pass vacuously.

Freeze output safety: the freeze command refuses symlink output paths,
pre-existing files, output paths outside the repository root, identical
output/receipt paths, and any symlink component in the output parent chain —
every existing ancestor is walked, not just the nearest. Intervention artifact
digests are computed only after relpath shape, per-component symlink,
realpath containment and committedness checks pass (validation-safe read —
the freeze never reads bytes through a symlink escape). The receipt is validated for consistency with the
frozen document values (base commit and corpus digest) before it is written.

## Honest limits — what the validator does NOT establish

1. Timestamps are self-declared; wall-clock truth is not machine-verifiable.
   Git ancestry and server-side push times are independent corroboration but
   extend trust to the forge infrastructure.
2. Force-push/history rewrite is outside the threat model; mitigation is
   digest pinning dispersed across artifacts plus branch protection, and it
   is not complete.
3. The semantic truth of outcome independence is human judgment; the machine
   can only verify structural non-reference (vocabulary absence, exact diffs).
4. That no measurement was secretly executed outside this pre-registration is
   in principle unverifiable (whole-measurement selection bias).
5. Procedural well-formedness says nothing about the semantic adequacy of the
   hypothesis, cohort or endpoints.
6. The `frozen_bytes_immutable` rule is a protocol commitment verified by git
   history comparison and downstream digest binding, not by any single
   validation pass.

This schema does not establish detection quality, correctness, adequacy,
production acceptance or any measurement result.
