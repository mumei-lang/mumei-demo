# Fresh consumer GitHub-hosted adoption attempt — v0.7.4 readiness

**Result: `not_reached`.** The initial attempt seeded the empty public
[sandbox](https://github.com/mumei-lang/mumei-fresh-consumer-sandbox) but
stopped before dispatch. The separately preregistered diagnostic hit an
HTTP 403 at dispatch. No run, download, or independent validation
completed. Neither elapsed failure time is a ten-minute adoption result.

## Attempt 1: empty sandbox

The [protocol](2026-12-06-fresh-consumer-github-hosted-timing/attempt-1-preregistration.md)
and harness were hashed locally at **2026-12-06T09:12:10Z**, before the
first clone. Timing started immediately before that clone, excluding the
repository creation click and preflight. Success required a GitHub
Actions artifact download and independent `validated` result.
The input was the unmodified Python `add` fixture from
[#762's starter at `0480b67a65072b56ab60263c6a5c60bf262e4309`](https://github.com/mumei-lang/mumei-demo/tree/0480b67a65072b56ab60263c6a5c60bf262e4309/templates/audit-only-starter).
The sandbox now contains initial commit
`9264b31ac67b97ddcd7466f5fa0c73b2029aa3ef`; its tree exactly matches
the pinned starter's Git tree `e70eb3511ab1a4c916e8c9d9a155c3cabeffd1ce`.

| Milestone | UTC | Seconds from start |
|---|---|---:|
| Start before clone | 09:12:10.718686 | 0.000 |
| Clone completed | 09:12:11.044170 | 0.325 |
| Template copied | 09:12:11.055178 | 0.336 |
| Commit created | 09:12:11.065176 | 0.346 |
| Push completed | 09:12:12.233048 | 1.514 |
| Stopped at workflow registration lookup | 09:12:12.476263 | 1.758 |

The registration poll expected JSON from `gh workflow list --json path`
and failed with `JSONDecodeError: Expecting value: line 1 column 1
(char 0)`. The preflight command had printed no output before the
workflow existed. That fits the observed parse error, but stdout from
the exact failed lookup was not separately retained. We stopped rather
than altering the procedure. Queue, start, completion, download and
checker milestones are **not reached**.

## Separate diagnostic: already-seeded sandbox

The [diagnostic protocol](2026-12-06-fresh-consumer-github-hosted-timing/diagnostic-preregistration.md)
and harness were hashed at **2026-12-06T09:12:48Z**. This was a new
checkout of the **already-seeded** sandbox after the workflow was
registered; there was no second initial push or template copy.

| Milestone | UTC | Seconds from start |
|---|---|---:|
| Start before clone | 09:12:48.153880 | 0.000 |
| Clone completed | 09:12:48.710233 | 0.556 |
| Pinned tree checked | 09:12:48.712103 | 0.558 |
| Dispatch denied | 09:12:49.148922 | 0.995 |

`gh workflow run mumei-audit.yml --ref main` returned
`HTTP 403: Resource not accessible by integration`. The GitHub integration
could push the starter but was not authorized to dispatch that workflow.
The [dispatch endpoint](https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event)
requires repository **Actions: write** for an installation token. The
403 does not identify which permission or policy denied the request.
GitHub subsequently listed the workflow as `active` and listed zero runs
for the pinned sandbox commit. There is therefore no run JSON, job log,
artifact ZIP, or checker output to publish. The JSON captures below are
repository API snapshots, **not** a workflow run's metadata.

## Friction and next measurement

The registration lookup should handle an absent workflow as a pending
state and use the REST JSON object for an unambiguous empty result.
Separately, a Git push succeeded but the integration was not authorized
to dispatch the workflow. The next fresh timing needs an empty sandbox
and an actor with Actions write/dispatch permission. A maintainer can
dispatch this now-seeded sandbox to confirm hosted execution and artifact
delivery, but that cannot complete or replace attempt 1.

## Digest pins

Paths are relative to the [capture directory](2026-12-06-fresh-consumer-github-hosted-timing/).
The two published client logs replace the local home directory prefix
with `<local>/`; raw originals remain in the measurement workspace.
Their original SHA-256 values are `450933a5faaa99184b21b3517eceb889b09200d5ad7ebe074197683c7682f1ab`
and `79dcb91cea33f2a692f684753c21ab0da31ca30b6b4944108076e1518292c895`, respectively. Timelines and API
snapshots are unchanged.

| Capture | SHA-256 | Bytes |
|---|---|---:|
| `attempt-1-preregistration.md` | `e18fad941c75a158526b5e63947996dab7964459ab14e035f9b4c04f3d28f0b7` | 2858 |
| `attempt-1-timeline.json` | `a36477873cd2dd37477137afb3a8bfd8f68e8dddc78ac384094285720cd75344` | 977 |
| `attempt-1.log` | `1def30c5d29aa50350ccebc18e56d1e107741bfa6d683d0d2d201023b051628c` | 1438 |
| `diagnostic-preregistration.md` | `9e85be13dd6d9fd934d829343e9cf950f8c41c5fee8a718067afcecb2be3fa07` | 1105 |
| `diagnostic-timeline.json` | `092f43ea3c20395811f7796daa3f63387a411f779714bf6a5be90df0ee2bae74` | 762 |
| `diagnostic.log` | `39bca36d56c57ff437804a836a07c8978f53a9bf05cb2fb1514d17976d50952f` | 1349 |
| `sandbox-runs.json` | `a2790a384d7d281e7395679000c35d27768d89dbd7052f725b8f4688beb59915` | 36 |
| `sandbox-workflows.json` | `b876f25d31d7fea443603f04fc1751e6eb97b6aad2acdbe47a41640882151697` | 568 |
| `v074_hosted_adoption_measure.py` | `c2153f13619f9862b6a6be784596c780cd5f40d5e8ce2458ed5b3a947862f1d6` | 5289 |
| `v074_hosted_adoption_diagnostic.py` | `562df91fedb6ca362f913a258becaae267b79f96b6647a42a0cac86391a56743` | 4023 |
