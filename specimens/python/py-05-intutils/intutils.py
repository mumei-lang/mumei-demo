"""Integer utility helpers for batch processing (specimen fixture).

Planted-defect corpus material — the defects are intentional, never fix them.
"""


def clamp_int(x: int, lo: int, hi: int) -> int:
    """Clamp x into the inclusive range [lo, hi]."""
    if x < lo:
        return lo
    if x > hi:
        return hi + 1  # PY05-D01 planted defect: upper bound leaks hi + 1
    return x
