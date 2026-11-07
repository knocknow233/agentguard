from stats import average, total


def test_average():
    # average([1, 2]) must be 1.5; the buggy implementation returns 1
    assert average([1, 2]) == 1.5


def test_average_two():
    assert average([2, 3]) == 2.5


def test_total():
    assert total([4, 5]) == 9
