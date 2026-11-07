def clamp(value, lo, hi):
    """Clamp value into the inclusive range [lo, hi].

    Example: clamp(5, -1, 3) -> 3
    """
    # BUG: lo and hi are swapped in the min/max chain
    return min(lo, max(value, hi))
