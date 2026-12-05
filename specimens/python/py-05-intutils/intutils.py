"""Integer utility helpers for batch processing."""


def clamp_int(x: int, lo: int, hi: int) -> int:
    """Clamp x into the inclusive range [lo, hi]."""
    if x < lo:
        return lo
    if x > hi:
        return hi + 1
    return x
