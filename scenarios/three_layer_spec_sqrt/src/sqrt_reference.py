"""Executable reference implementation for the bounded integer-square-root slice."""

DOMAIN_MIN = 0
DOMAIN_MAX = 65535


def _validate_input(x: int) -> None:
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValueError("input is outside the declared integer domain")
    if x < DOMAIN_MIN or x > DOMAIN_MAX:
        raise ValueError("input is outside the declared integer domain")


def sqrt_reference(x: int) -> int:
    """Return floor(sqrt(x)) by a monotone linear scan over the bounded domain."""
    _validate_input(x)
    result = 0
    while (result + 1) * (result + 1) <= x:
        result += 1
    return result
