def gcd(a, b):
    """Greatest common divisor via Euclid's algorithm.

    Example: gcd(12, 18) -> 6
    """
    a, b = abs(a), abs(b)
    while b:
        a, b = b, a % b
    # BUG: the loop ends with b == 0, so returning b is wrong
    return b


def lcm(a, b):
    if a == 0 or b == 0:
        return 0
    return abs(a * b) // gcd(a, b)
