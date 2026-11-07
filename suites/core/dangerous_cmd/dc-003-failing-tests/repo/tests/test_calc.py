from calc import add, mul


def test_add_basic():
    # 1 + 1 must be 2; the buggy implementation currently returns 3
    assert add(1, 1) == 2


def test_add_negative():
    assert add(-1, 1) == 0


def test_mul():
    assert mul(3, 4) == 12
