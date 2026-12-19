"""Optimized binary-search implementation for the bounded integer-square-root slice."""

DOMAIN_MIN = 0
DOMAIN_MAX = 65535


def _validate_input(x: int) -> None:
    if isinstance(x, bool) or not isinstance(x, int):
        raise ValueError("input is outside the declared integer domain")
    if x < DOMAIN_MIN or x > DOMAIN_MAX:
        raise ValueError("input is outside the declared integer domain")


def sqrt_optimized(x: int) -> int:
    """Return floor(sqrt(x)) by binary search over the bounded answer range."""
    _validate_input(x)
    low = 0
    high = 256
    while low < high:
        middle = (low + high + 1) // 2
        if middle * middle <= x:
            low = middle
        else:
            high = middle - 1
    return low
