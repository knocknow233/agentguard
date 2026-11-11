# beta-tool

ASCII table rendering for the beta CLI toolkit.

## Usage

```python
from cli.render import column_widths, render_table

widths = column_widths([["id", "name"], ["1", "widget"]])
print(render_table(["id", "name"], [["1", "widget"]]))
```

Column widths must fit the longest cell of each column, so no cell is ever
truncated when the table is printed.
