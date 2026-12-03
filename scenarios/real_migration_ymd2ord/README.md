# Real migration golden path: `_CalendarOffset._ymd2ord`

This fixture is the first implementation slice of mumei-demo#475. It preserves the candidate selected in #473 and records the requirement-review state for `dateutil.tz._tzfile._CalendarOffset._ymd2ord`.

The reviewed contract is `mumei/ymd2ord.mm`. It deliberately bounds the formal domain to integer years `1970..9999` and valid Gregorian month/day inputs. Invalid dates, Python `bool` input behavior, and earlier years are not silently modeled as host behavior; they are classified in `requirements.json`.

The finite host observations were collected from the pinned upstream dateutil source during candidate analysis. They cover epoch, pre-epoch, month rollover, leap/non-leap February rollover, century leap/non-leap behavior, and adjacent-date monotonicity. Rows outside the reviewed year domain remain finite observations only. Nothing here claims semantic equivalence between the Python host implementation and the reviewed Mumei atom.

`generated_weak_true_true.mm` is retained byte-for-byte as migration provenance. It is the original generated weak skeleton (`requires: true`, `ensures: true`) and is not adoption evidence. The evidence pack marks it `provenance_only` so a consumer can distinguish "the generator produced this artifact" from "this artifact supports migration correctness".

`requirements.json` now records the domain decisions behind the reviewed contract: month validity and valid Gregorian days are caller assumptions, valid-day handling is a deliberate refinement, and the year bound is a deliberate first-slice refinement informed by the arithmetic model.

A notable specification-refinement detail from this implementation slice: the first draft carried `719162` as the epoch ordinal, but direct source inspection shows `datetime.date(1970, 1, 1).toordinal()` is `719163`. The contract and fixture now use `719163`; mutation controls and correspondence observations guard this boundary.

Run the deterministic fixture check:

```bash
python3 scripts/check_ymd2ord_golden_path.py --output /tmp/ymd2ord-check.json
```

With a Mumei binary available, the test suite also verifies the contract and mutation controls.

Consumer re-check:

```bash
python3 scripts/verify_ymd2ord_evidence.py --json
```

The re-check recomputes the committed artifact digests, reruns the deterministic fixture checks, and reruns `mumei verify` when a binary is available. It also reruns the pinned mutation-control matrix, including the known insensitive valid-month-precondition mutation that is recorded as a fidelity gap. It reports `host_semantic_equivalence`, business/domain adequacy, and years before 1970 as not established, separates assumed constructor-invariant correspondence, and marks invalid-date host behavior unsupported rather than allowing those edges to remain implicit.
