"""Tiny match metrics."""


def win_rate(wins, losses):
    # BUG: operands inverted -> win_rate(3, 1) returns 0.25 instead of 0.75
    return losses / (wins + losses)


def games_played(wins, losses):
    return wins + losses
