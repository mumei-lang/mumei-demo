# Intended behaviour of `Div32` (Go `math/bits`)

The upstream documentation below is quoted verbatim.

```go
// Div32 returns the quotient and remainder of (hi, lo) divided by y:
// quo = (hi, lo)/y, rem = (hi, lo)%y with the dividend bits' upper
// half in parameter hi and the lower half in parameter lo.
// hi must be < y otherwise the behavior is undefined (the quotient
// won't fit into quo).
func Div32(hi, lo, y uint32) (quo, rem uint32)
```

## Function to specify

Specify the function `div32_overflow(hi: i64, y: i64) -> i64`. It models only
the quotient-overflow outcome of `Div32(hi, lo, y)` for 32-bit unsigned `hi` and `y`.

- `hi`: the upper half of the dividend.
- `y`: the divisor.
- `result`: 1 when the call reports a quotient overflow, 0 otherwise.
