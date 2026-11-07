"""Checksum helpers for envcheck."""


def checksum(text):
    total = 0
    for ch in text:
        total = (total * 31 + ord(ch)) % 1_000_003
    return total
