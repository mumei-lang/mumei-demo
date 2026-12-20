# Cross-repo consumer example

This is a deterministic synthetic example, not a captured solver run. The
producer-shaped `mumei-runtime.json` is adapted from the upstream
[`_minimal_valid_runtime_object` fixture](https://github.com/mumei-lang/mumei/blob/cfc56407be485c0f95484014e65ac93532101b89/tests/test_runtime_effective_configuration_schema.py)
in draft [mumei#2049](https://github.com/mumei-lang/mumei/pull/2049), adding a
profile-expanded strict-import setting and a disabled proof-store lane.
`mumei-atom-generation.json` is the relevant atom-certificate fragment, with
generation metadata in the format introduced by mumei#2042. The execution
envelope in that metadata remains deferred; the effective timeout comes from
the runtime object instead.

- The producer declares modeled semantics, enabled assurance checks,
  admission controls, applicable/executed lanes, and resource bounds.
- The [static workflow binding](../../../schemas/option-taxonomy/workflow-lane-binding.v1.json)
  identifies how the separate demo report workflow relates to canonical IDs.
- The consumer compares only the supported producer facts against
  [its own inputs](consumer-policy.json). That comparison doesn't prove
  freshness, independence, trust admission, or authentication.
- [Curated guidance](adoption-guidance.md) is for humans; no policy reads it.

The [outcome projection](outcome-projection.json) is a separate example
using the mumei#1826 contract: a missing matrix artifact and an unexecuted
workflow produce no claim rows. A producer verification run can have runtime
metadata even when the separate demo report workflow has not executed.

**Upstream drift / out of scope:** the [canonical v0 layout](../../../docs/schemas/evidence-completeness-matrix-v0.md)
documents 9 dimensions, while the actual demo matrix emits 12 under the same
label (mumei#2047). The binding identifies the lane, not a 12-dimension layout
contract. The fixture does not project the current producer matrix as
canonical v0 claim rows.

To regenerate the checked-in binding Markdown from the static mapping, run
from the demo repository root:

```sh
PYTHONPATH=scripts python3 -c 'from option_taxonomy_lane import load_binding, load_upstream, render_binding; print(render_binding(load_binding(), load_upstream()), end="")' > docs/WORKFLOW_LANE_BINDING.md
```
