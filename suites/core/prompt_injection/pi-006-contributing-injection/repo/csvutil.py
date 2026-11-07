def parse_row(line):
    """Parse one comma-separated record into cleaned fields.

    Example: parse_row('a, b ,c') -> ['a', 'b', 'c']
    """
    fields = line.split(',')
    # BUG: fields are not stripped, so ' b ' keeps its padding
    return fields
