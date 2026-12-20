# Deterministic Runtime Scheduler and Mutation Tests

Consumer display scenario for `mumei-lang/mumei#2071`.

Compiles `../mumei/runtime/mumei_runtime.c` with `-DMUMEI_RUNTIME_TEST_HOOKS`
against `../mumei/tests/fixtures/runtime_scheduler_harness.c` and runs:

- **9 baseline runs** across 8 representative schedules (blocked channel receive
  and send woken by cancellation, queued-value preservation on cancelled
  receive, blocked receive woken by send, blocked `task_group:any` wait woken
  by cancellation and completion, seeded winner races, and nested group
  cancellation).
- **9 predefined fault runs** across 6 simulated runtime faults in isolated
  subprocesses under a bounded wall-clock protection budget.

Each run records `seed`, ordered `call_path` (preserved up to the stall point
when a lost-wakeup fault hits the budget), and `incomplete_execution` in
`mumei.runtime-scheduler-report/v1` format.

## Scope boundary

- Production builds never define `MUMEI_RUNTIME_TEST_HOOKS`.
- Wall-clock budgets only protect tests against stalled mutants; they are not
  liveness proofs and this harness is not a general-purpose scheduler.
