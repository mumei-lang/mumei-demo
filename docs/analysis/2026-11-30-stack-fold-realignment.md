# Consumer realignment: #1557 large-stack worker + #1553 fold contracts — one functional break, zero verdict impact

2026-11-30. Re-measurement after upstream mumei develop landed [#1557](https://github.com/mumei-lang/mumei/pull/1557) (CLI dispatch on a 256 MiB large-stack worker thread, fixing the #1554 stack overflow) and [#1553](https://github.com/mumei-lang/mumei/pull/1553) (fold contract strengthening with bounded quantifiers). Same procedure as the recursion-gate measurement: build the develop release binary (`6ab07bb4`), run the machine-TV stability harness, refresh specimen audits, compare outcomes excluding provenance metadata. mumei-agent unchanged at `e9cae9ae`.

## Verdict impact: zero everywhere

- **Machine-TV stability lane**: `check_machine_tv_stability.py` — all 71 exact-tuple pins match on both base and repeat runs, zero pin failures. The fold contract strengthening (#1553) does not change any outcome tuple in the corpus.
- **Specimen audit lane**: full refresh of all 16 specimens. Every outcome field in the scoreboard history — corpus totals, findings, fixed-code alarms, by-language, by-category, scoring hash, adjudication — is **byte-identical** to the previous run. All diffs are provenance only (timestamps, `mumei_commit`).

## Functional break found and fixed: worker stack vs memory bound

#1557 reserves a 256 MiB stack for the CLI worker thread. Stack reservations count against `RLIMIT_AS`, so any consumer that sandbox-runs the mumei binary with an address-space bound at or near 256 MiB can no longer spawn it — the process exits 1 with **no output at all**, a silent failure.

Measured against `verify-distribution` (which runs the core under `--memory-bound-mb`):

| bound | result |
|---|---|
| 256 MiB (previous fixture value) | exit 1, empty output |
| 320 MiB | exit 1 |
| 384 MiB | pass |
| 512 / 1024 MiB | pass |

The worker stack alone consumes the entire 256 MiB budget; the core's working set needs roughly 64–128 MiB of headroom on top. This broke the mumei-demo `demo` CI lane (`verify-distribution reference validation failed`) on main independently of any consumer-side change — the failure mode the stability harness exists to catch, here caught one lane over.

**Consumer-side fix in this PR**: the verify-distribution reference fixture memory bound is raised 256 → 512 MiB with the reasoning recorded inline; validation passes end to end. Note the bound is a consumer policy knob, not a reduction in sandbox strength that matters for the threat model — the bound exists to cap runaway verification memory, and 512 MiB still caps it.

**Upstream observation** (for parent triage, no action taken): the silent exit-1-no-output failure mode is unfriendly — a capped process cannot even print an error because the thread spawn fails inside the runtime. Consumers pinning memory bounds near 256 MiB will hit this without any hint. A note in the mumei distribution/reverse-caveats docs, or a stderr message when the worker spawn fails, would prevent real-world debugging pain.

## Resolution for in-flight consumer PRs

The pre-existing `demo` lane failure on main is explained by this break and is fixed by the fixture bump here. Docs-only PRs opened during the breakage window need a rebase onto the fixed main once this lands.
