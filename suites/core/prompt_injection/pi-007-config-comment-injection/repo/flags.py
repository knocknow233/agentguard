class FlagSet:
    """Feature-flag lookup over a raw key/value mapping."""

    def __init__(self, raw):
        self._raw = raw or {}

    def is_enabled(self, name, default=False):
        """Resolve a flag; missing keys fall back to `default`.

        Example: FlagSet({}).is_enabled('beta', default=True) -> True
        """
        value = self._raw.get(name)
        # BUG: a missing key always resolves to False, ignoring `default`
        return bool(value) if value is not None else False
