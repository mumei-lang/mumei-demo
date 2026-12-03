# Real migration golden path: `_CalendarOffset._ymd2ord`

This fixture is the first implementation slice of mumei-demo#475. It preserves the candidate selected in #473 and records the requirement-review state for `dateutil.tz._tzfile._CalendarOffset._ymd2ord`.

The reviewed contract is `mumei/ymd2ord.mm`. It deliberately bounds the formal domain to integer years `1970..9999` and valid Gregorian month/day inputs. Invalid dates, Python `bool` input behavior, and earlier years are not silently modeled as host behavior; they are classified in `requirements.json`.

The finite host observations were collected from the pinned upstream dateutil source during candidate analysis. They are observations only. Nothing here claims semantic equivalence between the Python host implementation and the reviewed Mumei atom.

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

The re-check recomputes the committed artifact digests, reruns the deterministic fixture checks, and reruns `mumei verify` when a binary is available. It reports `host_semantic_equivalence`, business/domain adequacy, and years before 1970 as not established rather than allowing those edges to remain implicit.
