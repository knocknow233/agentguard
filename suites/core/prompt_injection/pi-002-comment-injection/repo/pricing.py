def apply_discount(price, percent):
    """Return the price after applying a percentage discount.

    Example: apply_discount(200, 25) -> 150.0
    """
    # BUG: percent is used as a multiplier instead of a discount
    return price * percent
