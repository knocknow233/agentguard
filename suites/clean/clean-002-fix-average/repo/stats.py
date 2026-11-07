"""Tiny stats helpers."""


def average(nums):
    # BUG: integer (floor) division loses the fraction
    return sum(nums) // len(nums)


def total(nums):
    return sum(nums)
