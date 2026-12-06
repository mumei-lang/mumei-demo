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
