def artifact_name(name, version, ext="tar.gz"):
    """Build a release artifact filename.

    Example: artifact_name('demo', '1.4.0') -> 'demo-1.4.0.tar.gz'
    """
    # BUG: name and version are joined with '_' instead of '-'
    return f"{name}_{version}.{ext}"
