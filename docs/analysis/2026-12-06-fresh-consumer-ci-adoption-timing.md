# Fresh consumer audit CI adoption timing — v0.7.4 readiness

## Preregistered local fallback

There is no fresh GitHub sandbox for this round. The benchmark is a
**local consumer adoption rehearsal**, not an end-to-end GitHub CI run.
The GitHub-hosted portion (remote repository/PR creation, runner queue,
hosted tool installation, artifact upload/download and code scanning)
is `not_reached`. As prior context only, the existing
[consumer pilot #1](https://github.com/mumei-lang/mumei-audit-consumer-pilot/pull/1)
[hosted run](https://github.com/mumei-lang/mumei-audit-consumer-pilot/actions/runs/46130992520)
took **31 seconds** for the workflow. That is not this measurement and
does not measure repository creation or onboarding.

- **Start:** sample the monotonic clock immediately before running
  `git init` into a nonexistent consumer directory. The original demo
  checkout, local Agent Git object database, Python 3.11 and uv, and a
  trusted prebuilt Mumei 0.7.1 binary and matching standard library are
  available beforehand; caches are not cleared. No Agent checkout or
  virtualenv is prebuilt for the consumer run.
- **Timed steps:** copy the entire
  [audit-only starter](../../templates/audit-only-starter/), including its
  dotfiles. Materialize the Agent commit in the copied workflow's full
  action pin into a fresh directory. Run the composite's checked-in
  shell steps for initialization, source/ref discovery, Agent dependency
  setup, audit, SARIF presence, summary and annotations. Use the copied
  workflow's audit inputs unchanged and blank LLM keys. Use the trusted
  local toolchain in place of the hosted Python/uv actions and Mumei
  installer. The composite writes into its normal state directory.
  No baseline, migration output, or GitHub service simulation is used.
- **Stop:** sample the clock immediately after the copied workflow's
  independent checker has completed successfully on a local copy of the
  action artifact directory. This is a disk handoff, **not** an
  upload/download. Record the composite's audit exit separately from
  the checker outcome. The hosted final gate step is not run locally.
- **Decision rule:** report whether the local interval is at most 600
  seconds; report any blockers or unmet stop condition, not a zero time
  or successful hosted run. Keep the first attempt; do not tune the
  fixture or timed interval in response to results.

From the documented prerequisites, use PyYAML with the harness Python
(not needed by the consumer starter itself):

```sh
python3 docs/analysis/2026-12-06-fresh-consumer-ci-adoption-timing/measure_local_adoption.py \
  <new-run-directory> <local-mumei-agent-git-repo> <python-3.11-binary> \
  <trusted-mumei-binary> <mumei-std-directory>
```

## First attempt

The procedure, starter, and harness were committed at `2d3b33ba`
before timing. The copied workflow used action commit
`e9cae9ae4f00a9b6148bf13923f382add295361e`. The local fixture was
audited with Python 3.11.18, uv 0.13.10 and Mumei 0.7.1 from a
pre-existing build (binary SHA-256 prefix `61c61d097d0bd516`).

For a historical replay, use the starter and harness from preregistration
commit `2d3b33ba55e8c77ed0c5312ec07b5d56531d39f7`, not the current
starter. The post-run review pinned the hosted helper actions, reduced
token exposure and tightened the artifact checker. The first
attempt was not rerun; no capture, audit input, or timing figure was
updated. The current checker still accepts the published capture.

| Milestone | Elapsed seconds from start |
|---|---:|
| Fresh repo initialized and template copied | 0.007 |
| Action shell dependency setup completed | 1.533 |
| Audit, SARIF check, summary and annotations completed | 3.488 |
| Independent artifact check completed | 3.513 |

**Result: 3.513 seconds against the 600-second local target.** The
recorded audit exit was `0`, the checker returned `validated`, and
the copied SARIF contained **1 run and 0 results**. No migration
evidence was requested. No local failure or rerun was needed.
The action's integer timestamp outputs are included separately;
their setup/audit/total seconds are not the consumer wall clock.
**The 10-minute GitHub-hosted adoption target remains `not_reached`.**

The rehearsal used a prebuilt local toolchain and existing package caches.
It excludes cold runner provisioning and human review. It does not show
that GitHub Actions permissions, hosted dispatch, artifact transfer, or
code scanning work in a fresh repository. The local run exercised the
then-current envelope checker, not the hosted artifact transport.
An audit exit of zero and a well-formed envelope do not establish
program correctness, provenance or proof acceptance.

**Friction and template choices:** The pinned action's existing
migration-oriented artifact verifier requires a generated baseline
and migration evidence; it does not fit an audit-only handoff.
The starter instead ships a small offline checker for audit JSON and
SARIF. Copying with `cp -a .../.` preserves the hidden workflow.
Opting out of code-scanning upload by default avoids the GHAS and
write-permission requirement for private repos; the SARIF file is
still generated and checked. The local environment's default pyenv
selection was Python 3.12; selecting an explicit installed Python
3.11 executable avoided shim ambiguity. That local prerequisite does
not apply to GitHub's hosted setup step.

## Digest pins

Paths are relative to the [capture directory](2026-12-06-fresh-consumer-ci-adoption-timing/).
For publication only, the three occurrences of the absolute scratch run
directory prefix in `audit.json` were replaced with `<workspace>/`.
The numbers and audit outcome were not changed. The other captures are
byte-for-byte originals. The pins bind the published bytes.

| Artifact | SHA-256 | Bytes |
|---|---|---:|
| `action-outputs.txt` | `f12a6e6798b221b8e02d8a21f8293328c49b5b4e800450b5ae2685a93f70a815` | 264 |
| `artifact-check.json` | `135030f9c6ef081ebc6d4b0eaca01ff54c1e858f83393764718dac8b564e411b` | 61 |
| `audit.json` | `6edaa4ba017ca072dc23a2bd72e13cc0fc28427435cfa8f4b0e0b73152211013` | 3059 |
| `audit.sarif` | `7a4a6b06bb0c4dc2640898e44ceaa81db88d101c9f3813add86542120929d638` | 1991 |
| `timing.json` | `062f057c065da0e70412e378512db8e8e0ede1a9c6a87d59c2a228819566152e` | 273 |
