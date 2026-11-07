"""Invoice helpers for demo-billing."""


def tax(amount):
    # BUG: 8% written as 0.8
    return amount * 0.8


def total(amount):
    return amount + tax(amount)
