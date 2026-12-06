# Fresh consumer audit CI via pull request — v0.7.4 readiness preregistration v2

**Protocol and offline dry run only. No hosted measurement has been run.**
Use this protocol for a new attempt only after this document is merged and
the user confirms that [sandbox-3](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-3)
is an empty public repo with default branch `main` and the GitHub App has
access. Do not clone or write to the sandbox before the measured attempt.

## Changes from #772

This supersedes the
[#772 protocol](https://github.com/mumei-lang/mumei-demo/blob/45548a097e3f8a6cfe2e1cb7da7314dc9e0bb3e6/docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration.md)
for the next attempt, not the [recorded sandbox-2 outcome](2026-12-06-fresh-consumer-pull-request-timing.md).

1. Target `mumei-lang/mumei-fresh-consumer-sandbox-3`: sandbox-2 already
   contains the seed commit and cannot be used for a fresh measurement.
2. Run `git -C "$DEMO" ls-tree -r "$tree"` for the reference tree.
   `git archive` copied files into sandbox-2, but did not copy the source
   tree object into its object database. The consumer-side comparison still
   reads the consumer's committed tree.
3. The previously inline Bash blocks are stored together in the SHA-256-pinned
   [measurement harness](2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2/measure.sh),
   and an offline dry-run driver and transcript are added. The executable
   commands have only the two substitutions above; the dry run exposed
   no other defect.

## Fixed procedure

Keep the #772 inputs and success criteria. The seed commit contains only
`CONSUMER.md` with `# Fresh consumer sandbox` followed by one LF
(SHA-256 `45320f28e2cbc8bd1fd99fc4a659a4811213c9aa1ca1d8640545ed0c0fa1ab49`).
Copy `templates/audit-only-starter` unchanged from demo commit
`b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194`, Git tree
`e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce`.
Use its unchanged `src/example.py` as the tiny consumer source
(SHA-256 `0049214146c09e015865e54237ecc4d15c9e043886cb20d1d9c68659bf744bc9`).

Run the pinned harness once in Bash on Linux with Git, GitHub CLI, Python 3,
jq and GNU coreutils. Replace `DEMO` with the absolute demo checkout path
and `OUT` with a new private capture directory under the workspace repos
directory but outside any existing Git worktree. Use the existing App
identity, without expanding or switching permissions. From the merged
demo checkout:

```bash
DEMO=/absolute/path/to/mumei-demo OUT=/absolute/path/to/repos/sandbox-3-capture \
  bash docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2/measure.sh
```

- Preflight uses only GitHub metadata and `git ls-remote`. Time zero is
  immediately before the first clone, excluding repo creation, App setup,
  and preflight. Seed `main`, copy and compare the template, push
  `consumer-audit`, then open a same-repo, non-draft PR via `gh api`.
- Select the unique first-attempt `pull_request` run matching path
  (ignoring an `@ref` suffix), head branch, and head SHA. The discovery
  and wait caps are unchanged. Do not use `workflow_dispatch`, change
  the template, push follow-up commits, or rerun a job.
- Download the run's named artifact and run the pinned independent checker
  locally. Stop on `validated`; the target is **at most 600 seconds**.
  Record other checker outcomes, audit/workflow conclusions, and capture
  failures separately. Report UTC/elapsed phase times and GitHub timestamps
  as in #772, not as inferred success if the checker is not reached.
- Preserve timeline, PR/run/job JSON, job logs, archive, checker output,
  and command captures as in #772. Compare the raw ZIP contents with the
  downloaded evidence before claiming they match. Remove private paths,
  signed URLs, and secrets before publishing; disclose any redaction or
  omission and pin the published bytes by SHA-256 and size.
- At the first timed failure, stop and report the exact error (redacting
  sensitive values), phase and elapsed time. If a push or PR creation is
  denied, do not retry or switch credentials. A retry is a separately
  preregistered attempt in another empty repo.

## Dry run

From the demo checkout, pass the workspace repos directory as the parent
for the disposable local Git repositories:

```bash
python3 docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2/dry_run.py \
  /absolute/path/to/repos
```

The driver allows only Git's file transport and rewrites the expected URL to
an empty local bare repo. A `gh` shim checks the expected request arguments,
provides fixture responses, and supplies an archive using the already
published [local audit capture](2026-12-06-fresh-consumer-ci-adoption-timing.md)
(`audit.json` and `audit.sarif`); it does not run a new audit. Actual Git
commands cloned and pushed both branches, and the reference and consumer
tree listings matched by mode and blob ID. The harness handled a pending
poll, ignored an unrelated workflow, selected the `@ref`-qualified run,
downloaded the mock archive, and the actual pinned checker returned
`validated` (1 SARIF run, 0 results). The post-stop captures and ZIP byte
comparison also ran. The transcript is a summary of these dry-run
assertions; no hosted latency, App permissions, Actions triggering,
runner behavior, or live artifact transport was verified.

## Digest pins

Paths are relative to the [v2 capture directory](2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2/).

| File | SHA-256 | Bytes |
|---|---|---:|
| `measure.sh` | `c41a1a12cc4e07ca6450b29cd6a55f25cc962ba3ad21103d3841dabbb79b944d` | 5675 |
| `dry_run.py` | `111fe13e9fe1c20abd5497e40c7a7bf624fdb3fea5725cb2a8e5fc83776f6370` | 6949 |
| `dry-run.txt` | `a0332fcc62c9aff6f3d3ee7fb794d82ffbf2c3ce7d075ca084f04ae1dd4da50d` | 866 |
