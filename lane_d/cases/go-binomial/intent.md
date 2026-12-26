# Intended behaviour of `(*Int).Binomial` (Go `math/big`)

The upstream documentation below is quoted verbatim.

```go
// Binomial sets z to the binomial coefficient C(n, k) and returns z.
func (z *Int) Binomial(n, k int64) *Int
```

## Function to specify

Specify the function `binomial_guard(n: i64, k: i64) -> i64`. It models
`z.Binomial(n, k)` only on inputs where `k <= 0` or `k > n`.

- `n`, `k`: the arguments of `Binomial`.
- `result`: the value of `z` after the call.
