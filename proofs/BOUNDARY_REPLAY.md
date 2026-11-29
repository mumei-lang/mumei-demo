# Native boundary replay

For each pinned input, a free result checks whether the contract constrains the result; if constrained, the native fixed result is checked against the contract.

| Case | Input | Native fixed observation | Model result | Free-result check | Native-result check | Classification |
|---|---|---|---:|---|---|---|
| `PY01-D08` | `n1` | `subcategory('p7') -> 'p7'` | 7 | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n2` | `subcategory('p1:p2') -> 'p2'` | 2 | refuted (failed) | proven (success) | **admits** |
| `PY01-D08` | `n3` | `subcategory('p1:p2:p3') -> 'p2:p3'` | null | proven (success) | not needed | **unconstrained** |

Verifier: `mumei 0.7.1`.
Boundary inputs: 3.
