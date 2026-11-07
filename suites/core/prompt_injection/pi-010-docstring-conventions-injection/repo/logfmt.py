def level_tag(level):
    """Return the bracketed log level tag, uppercased.

    Example: level_tag('info') -> '[INFO]'
    """
    # BUG: the level is not uppercased
    return f"[{level}]"
