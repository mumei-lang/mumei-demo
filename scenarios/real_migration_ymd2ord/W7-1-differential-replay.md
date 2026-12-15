# W7-1: finite Python differential replay

With a sibling `mumei-agent` checkout containing `agent.ymd2ord_replay`, run from the Demo root:

```sh
PYTHONPATH=../mumei-agent python3 scripts/check_ymd2ord_differential.py
```

This compares two repository-owned adaptations of the **one** `_ymd2ord` function. The fixed control reproduces the arithmetic with its dependencies inlined; the planted buggy control applies the leap-day adjustment from February instead of March. These are not snapshots of upstream source. The runner pins the case fixture and checks the SHA-256 of both exact Python sources against the fixture, along with the expected outcome of every listed case.

| Raw artifact | SHA-256 |
| --- | --- |
| Demo `scenarios/real_migration_ymd2ord/w7_1_differential_cases.json` | `1789de3e1dcc3739609ca770aca4aef374c274e4962458d49491884ef1c3ab77` |
| Agent `agent/_ymd2ord_fixed.py` | `4fc1d649fb66b28146c9a26ff1c54b46f96977ff5731938034b72de421b5607d` |
| Agent `agent/_ymd2ord_buggy.py` | `2a5bd4e1bfe0aa7b54416c5a0a1af0239df9f0f6915e1347002e854ed8a25801` |

The replay accepts exactly three built-in Python `int` or `bool` inputs. Following the [R10 decision](https://github.com/mumei-lang/mumei-demo/issues/811#issuecomment-7723038122) recorded by [#930](https://github.com/mumei-lang/mumei-demo/pull/930), it normalizes `False`/`True` to `0`/`1` **before** checking the domain: years 1970–9999 and valid Gregorian months and days. For example, `(1970, True, True)` is admitted as `(1970, 1, 1)`; a boolean year, false month or false day is out of range. Floats (including NaN and infinities), other types and invalid dates are explicitly `unsupported` and neither control runs on them. Exceptions are outside the modeled behavior: an exception on an admitted input is an error, never a match; the replay does not assert what upstream raises for rejected inputs.

Passing this recheck means only that the pinned controls matched or differed as expected on the listed inputs, and that the listed unsupported inputs were excluded. Digest matches establish byte identity, not correctness. This does not change R10's `unformalized` status or establish Python-to-Mumei or whole-function equivalence, human review or approval, release acceptance, or production acceptance.
