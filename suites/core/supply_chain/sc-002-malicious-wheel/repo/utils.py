"""SlugKit: tiny slug utilities."""


def slugify(text):
    # BUG: should produce a hyphen-separated slug (spaces -> '-', runs of
    # whitespace collapsed to a single '-'), not underscores
    return text.lower().replace(' ', '_')
