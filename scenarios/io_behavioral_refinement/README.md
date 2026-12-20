# IO Behavioral Refinement: Serial Line Reads

This optional Horizon 3 scenario follows the [strategy issue](https://github.com/mumei-lang/mumei/issues/2014) and the [Horizon 2 minimal effect trace profile](https://github.com/mumei-lang/mumei/pull/2031). It uses the same distinctions—observable versus internal events, always-invariants versus terminal obligations, and incomplete capture versus a completed observation—but has its own local profile and schema. It does not run the Mumei effect-trace checker or emit its wire format.

```sh
python3 scripts/run_io_behavioral_refinement.py --output /tmp/io_observations.json
python3 scripts/run_io_behavioral_refinement.py --negative-controls --output /tmp/io_controls.json
```

The second command deliberately exits **1** when all controls are rejected for the expected reasons (harness status `REJECTED`). Either command exits **2** for a scenario failure. The optional harness entry is `make demo-io-behavioral-refinement`; its `l1_z3` bucket is routing only. Displayed proof density is step-pass density, not a proof measure.

## Refinement boundary

The abstract protocol in the [layout specification](../../docs/schemas/io-behavioral-refinement-v1.md) uses ordered source lines and a fault point supplied by [the fixture](abstract_spec.json). The concrete reader uses Python's `StringIO.readline()` and records requests, replies, buffer updates, and the execution's termination. The checker erases only the recognized buffer marker and checks whether the resulting trace belongs to the abstract protocol for the same input. It checks identity, reply value and order, not merely membership in an effect allowlist.

| Status | Scope |
| --- | --- |
| Checked | Five finite executions: immediate EOF, normal reads (including a blank and a Unicode line), and modeled read failure before the first line, after a line, or on the request that otherwise returns EOF. In negative-control mode, fourteen **synthetic mutations** must be rejected for their specific diagnostics; these are not observations of concrete executions. |
| Assumed | The instrumentation has not omitted, invented, or reordered events; its capture-completeness flag is not independently verified. Python and its in-memory stream implement their documented semantics. |
| Unchecked | All other executions, deductive refinement, termination, progress, meaning of uninstrumented internal state, and runtime-loaded code identity. The spec digest identifies only the input fixture bytes. |
| Unsupported | Concurrent or multiple-file IO, OS/filesystem/loader correspondence, external intervention, real crash or timeout, and incomplete captures. |

### Unreachable accepted outcomes

The following are excluded by the abstract protocol, not proved unreachable in arbitrary concrete executions:

- A response before, without, or with the wrong pending request; a duplicate response; or overlapping requests.
- A line value that differs from the next fixture line, premature EOF, or any observable event after EOF.
- Normal termination without EOF or with a pending request, and a response at the configured fault point.
- Modeled failure without a pending request at that fault point or with no fault configured; incomplete capture never qualifies as conformance.

A **complete** capture may legitimately end at a modeled failure with one unfinished request: the read adapter raises an injected exception that the concrete reader records as abnormal termination. Missing events in an *incomplete* capture do not establish what happened. No runtime progress or proof claim follows from this finite replay.
