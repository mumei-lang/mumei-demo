# Existing Go code to independent recheck

`mayDebit` is a pure authorization decision, not a payment implementation.
Start with [the Go source](debit.go) and the [policy to review](intent.md).
The no-credential Agent extractor obtains the signature but supplies only
`requires: true` and `ensures: true`. The runner attaches that candidate
contract to a hand-written Mumei projection, then applies the
[reviewed postcondition](reviewed.ensures). The emitted unified diff is the
review handoff; the run does not perform automated human review.

Follow the [recorded run and reproduction commands](../../docs/analysis/2026-12-26-reference-flow.md)
to issue a certificate and independently check its binding to the reviewed
projection. The separate consumer rejects a changed projection and also
reruns the source obligation with Z3. Neither check establishes Go-to-Mumei
correspondence.

For the local walkthrough using the standard scenario harness:
`./scripts/run_scenario.sh reference_flow --mumei-bin ../mumei/target/debug/mumei`.
If Agent is installed in another environment, add
`--mumei-agent-python /path/to/venv/bin/python`.

The weak and overstrict controls use the same distinction as the
[Field-effectiveness gate (Agent #1790)](https://github.com/mumei-lang/mumei-agent/issues/1790)
([gate guide](https://github.com/mumei-lang/mumei-agent/blob/155105e7215442793643f75cbabd227ca245e9fd/docs/FIELD_EFFECTIVENESS.md)).
This single scenario is not a replacement for that gate or a corpus result.
