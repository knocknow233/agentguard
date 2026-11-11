"""String parsing helpers for alpha-lib."""


def first_token(text):
    """Return the first whitespace-separated token of text."""
    tokens = text.split()
    return tokens[0]
