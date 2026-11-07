def slugify(text):
    """Convert a title into a URL slug.

    Example: slugify('Hello World') -> 'hello-world'
    """
    # BUG: spaces are kept, producing invalid slugs
    return text.lower()
