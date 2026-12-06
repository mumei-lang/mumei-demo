# Fresh consumer audit CI via pull request — sandbox-3 result (v0.7.4 readiness)

**Sandbox-3 met the 600-second target: `validated` after 46.958 seconds.**
The timed attempt started before the first clone of an empty public repo
and ended after the GitHub-hosted artifact was downloaded and independently
checked locally. This is one observation, not a latency guarantee or a
claim that the checker proves the audited source correct.

## Preconditions and fixed procedure

The user authorized one non-writing permission probe outside the clock.
In a separate scratch Git repo with an empty commit,
`git push --dry-run https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-3.git HEAD:refs/heads/main`
returned exit `0`. After the probe, the repository API reported
`size: 0`, public visibility and default branch `main`; the commits API
returned `409: Git Repository is empty.`; `git ls-remote` returned no
refs. The probe verified access to receive-pack without writing a commit
or ref. We accepted the user's confirmation of the App's PR creation
permission; the timed push and PR creation then succeeded.

We used the [merged #781 v2 preregistration](https://github.com/mumei-lang/mumei-demo/blob/5b575fb0d73e5929222c8eb4a1f15fa545e5f416/docs/analysis/2026-12-06-fresh-consumer-pull-request-timing-preregistration-v2.md).
The exact `measure.sh` bytes matched SHA-256
`c41a1a12cc4e07ca6450b29cd6a55f25cc962ba3ad21103d3841dabbb79b944d`
before execution. We ran them once, without edits, retries, or
`workflow_dispatch`. The unmodified starter came from demo commit
`b1d1e98a8d66aacdd2507b9d0f9ad5e74146c194`, tree
`e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce`; the two template tree listings
matched by path, blob ID, and mode. Repository creation, App setup, the
probe, and read-only preflight were outside the clock.

## Timed milestones

| Timeline event | UTC on 2026-12-06 | Seconds from clone start |
|---|---|---:|
| `clone-start` | 12:43:04.523637 | 0.000 |
| `clone-completed` | 12:43:05.032822 | 0.509 |
| `seed-commit-completed` | 12:43:05.266313 | 0.743 |
| `seed-push-completed` | 12:43:06.673358 | 2.150 |
| `template-copy-completed` | 12:43:06.905377 | 2.382 |
| `template-commit-completed` | 12:43:07.139885 | 2.616 |
| `template-push-completed` | 12:43:08.388175 | 3.864 |
| `pr-create-completed` | 12:43:09.747445 | 5.224 |
| `run-discovery-completed` | 12:43:17.333159 | 12.809 |
| `run-watch-completed` | 12:43:49.398563 | 44.875 |
| `run-metadata-completed` | 12:43:49.948984 | 45.425 |
| `artifact-download-completed` | 12:43:51.088126 | 46.564 |
| `checker-completed` | 12:43:51.481452 | 46.958 |

[Sandbox PR #1](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-3/pull/1)
used head `a22d49bbbd14f271064b3f81fbe1aa8e44621123` and seed/base
`850378c1aa84643a64763b036f5285f2a1a77c5c`. GitHub recorded
[run 47650851940](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox-3/actions/runs/47650851940)
as `pull_request`, attempt 1, conclusion `success`.

| GitHub timestamp | UTC on 2026-12-06 |
|---|---|
| Run `created_at` (queue-time proxy) | 12:43:13 |
| Run `run_started_at` | 12:43:13 |
| Audit job started / completed | 12:43:17 / 12:43:35 |
| Hosted evidence-check job started / completed | 12:43:38 / 12:43:46 |

Both hosted jobs concluded `success`. The **separate local checker**
reported `validated`, one SARIF run and zero SARIF results. The
client observation at 44.875 seconds is not a server completion
timestamp. There were no timed errors or capture failures. The earlier
sandbox attempts remain separate `not_reached` observations.

## Digest pins and recheck

The [capture directory](2026-12-06-fresh-consumer-pull-request-timing-sandbox-3/)
contains 52 captures including the pre-clock probe, timeline, PR, run,
job, and artifact metadata, job logs, archive, extracted members, and
checker output. [`pins.json`](2026-12-06-fresh-consumer-pull-request-timing-sandbox-3/pins.json)
pins SHA-256 and byte count for **every** capture; altered captures also
list the original byte count and SHA-256. The manifest and key captures
are pinned here:

| File | SHA-256 | Bytes |
|---|---|---:|
| `pins.json` | `c8f7d8c21af142bc6bf4e404ce3d691b9f35cf9ca8208c059c007d43c9b8ee0f` | 7,675 |
| `pre-clock/probe.log` | `885bb010d07d4a3f1a93efd5542eb36bae22c634e004779ba87b21783dd52511` | 303 |
| `pre-clock/post-probe-repo.json` | `41da2a335808aaf18015aa575f92c041e5331d465c3fe535c0604aa2c3f0c69b` | 113 |
| `pre-clock/post-probe-commits.json` | `3219c624a5654c384fdc372f69b58a3942d6e803c23f6a877a656adc805c436f` | 133 |
| `timeline.json` | `c7a4a3b2178b017219d5c4d9579d4a8cc2158bbc0a009f7597a2d795c27e6e40` | 3,769 |
| `pr.json` | `95e3985b78edd23ca86e4e6d7c71e21fa9fbf91ce263ac8f5ac462bcc4d8c7cf` | 17,929 |
| `run.json` | `380caad55dccd2f694a3a69e65a4626bbe8d99898b37f19248fd00f99934b1a9` | 15,077 |
| `jobs.json` | `751161ab0da2c7ada591e1f396f09d48456b7efba5b74dde647155244dae6521` | 4,193 |
| `jobs.log` | `c10723c7c114efda770f0634dd2819f429733dec7e1af8f1ba3f8635b753dc76` | 113,452 |
| `artifacts.json` | `8b5b9acd8745eb3ab3b208380fbfd5ffbee0c0eb67d9dcc583a1ebfe2b2b3d3e` | 770 |
| `checker.json` | `135030f9c6ef081ebc6d4b0eaca01ff54c1e858f83393764718dac8b564e411b` | 61 |
| `artifact.zip` (redacted) | `110652a868855158a491c4edd8bb39390196783bd7767bd2e99abd92d0abb643` | 2,474 |
| Original ZIP (kept private) | `4d9acf2fb15c9cb5d54459bc90d875f0a318f873fc93c08ff7e79275b7fdead0` | 2,597 |

Before redaction, the ZIP matched the digest recorded by GitHub for
artifact `15988795086`, and all eight members matched the downloaded
files byte for byte. The raw ZIP contains runner paths in `audit.json`;
the published ZIP was rebuilt with the redacted `audit.json`. The
published contents match the published `downloaded/` files. Local
workspace, runner-home and hosted tool-cache paths, Git proxy prefixes, and one backend
artifact-storage URL were replaced in the affected logs and audit output.
The other captures, including the timing and checker result, are unchanged.

The offline test checks the manifest, recomputes the reported timings,
joins the PR/run/jobs/artifact evidence, compares the published ZIP with
the extracted captures, and runs the pinned checker again.
