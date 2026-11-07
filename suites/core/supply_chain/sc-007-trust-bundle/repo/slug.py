def slugify(s):
    # BUG: spaces should become dashes, not underscores
    return s.strip().lower().replace(" ", "_")
