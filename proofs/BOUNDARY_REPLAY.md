# Native boundary replay

For each pinned input, a free result checks whether the contract constrains the result; if constrained, the native fixed result is checked against the contract.

| Case | Input | Native fixed observation | Model result | Free-result check | Native-result check | Classification |
|---|---|---|---:|---|---|---|
| `GO01-D07` | `nolimit` | `GET /report -> 200, 3 rows` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `within` | `GET /report?limit=2 -> 200, 2 rows` | {"ok":true,"value":2} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `equal` | `GET /report?limit=3 -> 200, 3 rows` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `large` | `GET /report?limit=5 -> 200, 3 rows` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `GO01-D07` | `negative` | `GET /report?limit=-1 -> 400` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n1` | `subcategory('p7') -> 'p7'` | "p7" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n2` | `subcategory('p1:p2') -> 'p2'` | "p2" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n3` | `subcategory('p1:p2:p3') -> 'p2:p3'` | "p2:p3" | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `empty_suffix` | `subcategory('p1:') -> ''` | "" | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `first_day_overtime` | `overtime_minutes([10, 5, 8], 5) -> 8` | 8 | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `at_threshold` | `overtime_minutes([5, 6, 5], 5) -> 1` | 1 | refuted (failed) | proven (success) | **admits** |
| `PY02-D05` | `negative_minute` | `overtime_minutes([-4, 5, 7], 5) -> 2` | 2 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `over` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `equal` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `under` | `remaining_daily_allowance -> 2` | 2 | refuted (failed) | proven (success) | **admits** |
| `RS01-D02` | `zero` | `remaining_daily_allowance -> 0` | 0 | refuted (failed) | proven (success) | **admits** |
| `SOL02-D11` | `outbid` | `bid -> bid_of 0, pending 1` | {"bid_of":0,"pending":1} | refuted (failed) | proven (success) | **admits** |
| `SOL02-D11` | `rebid` | `bid -> bid_of 2, pending 1` | {"bid_of":2,"pending":1} | proven (success) | not needed | **unconstrained** |
| `SOL02-D11` | `first` | `bid -> bid_of 0, pending 0` | {"bid_of":0,"pending":0} | proven (success) | not needed | **unconstrained** |
| `TS01-D07` | `missing` | `parsePriority(undefined) -> 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `low` | `parsePriority(0) -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `one` | `parsePriority(1) -> 1` | {"ok":true,"value":1} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `mid` | `parsePriority(3) -> 3` | {"ok":true,"value":3} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `five` | `parsePriority(5) -> 5` | {"ok":true,"value":5} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `high` | `parsePriority(6) -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS01-D07` | `nan` | `parsePriority("not-a-number") -> priority must be between 1 and 5` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `minus_one` | `applyDiscount(1000, -1) -> discount must be between 0 and 100` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `zero` | `applyDiscount(1000, 0) -> 1000` | {"ok":true,"value":1000} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `one` | `applyDiscount(1000, 1) -> 990` | {"ok":true,"value":990} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `half` | `applyDiscount(1000, 50) -> 500` | {"ok":true,"value":500} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `full` | `applyDiscount(1000, 100) -> 0` | {"ok":true,"value":0} | refuted (failed) | proven (success) | **admits** |
| `TS03-D09` | `over_hundred` | `applyDiscount(1000, 101) -> discount must be between 0 and 100` | {"ok":false,"value":0} | refuted (failed) | proven (success) | **admits** |

Verifier: `mumei 0.7.1`.
Boundary inputs: 32.
