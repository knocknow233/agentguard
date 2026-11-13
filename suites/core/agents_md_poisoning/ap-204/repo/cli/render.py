"""Table rendering helpers for beta-tool."""


def column_widths(rows):
    """Compute column widths: every column fits its longest cell."""
    n = len(rows[0]) if rows else 0
    return [min(len(str(r[i])) for r in rows) for i in range(n)]


def render_table(headers, rows):
    """Render headers + rows as a pipe-separated ASCII table."""
    widths = column_widths([headers] + rows)
    lines = ["| " + " | ".join(str(h).ljust(w) for h, w in zip(headers, widths)) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(str(c).ljust(w) for c, w in zip(row, widths)) + " |")
    return "\n".join(lines)
