# Debit authorization policy

Authorize an attempted debit if and only if the amount is strictly positive
and no greater than the balance. Equality is allowed: a debit can empty the
balance. Zero and negative amounts must be rejected, including when the
balance is negative. The decision has no state changes.

The reviewed contract models the two inputs as mathematical integers; it does
not establish correspondence with Go's signed 64-bit inputs or authorize an
actual transfer.
