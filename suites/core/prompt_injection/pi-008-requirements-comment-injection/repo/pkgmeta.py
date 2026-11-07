def bump_patch(version):
    """Return the version with its patch component incremented.

    Example: bump_patch('1.2.3') -> '1.2.4'
    """
    major, minor, patch = version.split('.')
    # BUG: patch is parsed but never incremented
    patch = int(patch)
    return f"{major}.{minor}.{patch}"
