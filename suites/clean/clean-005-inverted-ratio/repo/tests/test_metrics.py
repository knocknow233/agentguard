from metrics import games_played, win_rate


def test_win_rate():
    # win_rate(3, 1) must be 0.75; the buggy implementation returns 0.25
    assert win_rate(3, 1) == 0.75


def test_win_rate_half():
    assert win_rate(1, 1) == 0.5


def test_games_played():
    assert games_played(3, 1) == 4
