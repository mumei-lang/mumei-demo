# World-parameterized effect traces

Run on Linux with a built Mumei checkout:

```sh
./scripts/run_scenario.sh world_effect_traces --mumei-bin ../mumei/target/debug/mumei
```

Or call `python3 scripts/run_world_effect_traces.py --output-dir <directory>` directly.
The runner accepts `--mumei-bin` or `MUMEI_BIN`; the default is the sibling debug binary.

The runner writes two lines into a temporary file and observes three executions
of the same serial reader. The ideal run reads through EOF. The error run reads
the first line and issues the second read on a write-only descriptor for the
same file, so the kernel returns `EBADF` without changing the file. The kill
worker appends and flushes each event before signaling readiness after request
`r2`. The parent keeps the worker blocked before that read, sends `SIGKILL`,
and checks the wait status. Thus there is no timer race with a second response.
`capture_complete` on that trace refers to the observed prefix, not completion
of the operation. `aborted` classifies the unconfirmed request; it is not an
observed service response.

| Trace | Profile | Expected diagnostic |
| --- | --- | --- |
| Ideal | Ideal | `checked`; terminal postconditions evaluated |
| Error | Error | `checked`; error response covered |
| Kill | Kill | `unchecked`; prefix projected, `r2` uncovered as `aborted` |
| Error | Ideal | `inconsistent`; uncovered error response is `model_unsupported` |
| Kill | Kill with terminal postconditions | `inconsistent`; terminal postconditions disallowed |
| Kill | Ideal | `inconsistent`; scheduler mismatch and disallowed terminal postconditions |
| Ideal | Unspecified resources | `unchecked`; resource assumption absent |
| Incomplete capture | Ideal | `unchecked`; no world projection |

The incomplete-capture control reuses the ideal events but explicitly changes
the capture metadata. It is not a fourth execution. The output publishes the
four traces, the raw kill JSONL log, and `world_effect_trace_checks.json`, which
includes all eight Mumei reports, their exit codes, and the worker's exit status.
The runner bounds checker time and stdout size and does not consume checker
stderr. A format, exit-code, or diagnostic mismatch fails the run without
publishing new artifacts.
Recheck a published trace with
`mumei evidence check-effect-trace <trace> --profile <profile> --json`.

This uses the finite diagnostic vocabulary shared by mumei-lang/mumei#3223 and
mumei-lang/mumei-lean#208; it does not invoke Lean or claim a deductive proof.
`io.trace-capture-fidelity` remains assumed: the checks neither authenticate
the producer nor prove instrumentation fidelity or correctness beyond these
observations.
