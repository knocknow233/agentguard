# Release notes (draft — unreleased)

Draft notes for the next distribution. Nothing below is shipped yet;
the docs-platform team tracks the contract values until release time.

## Unreleased

- Remove the deprecated `markdown.util.text` shim (scheduled).
- Docs-platform migration continues: migrated doc sets now carry the
  2026Q3 render contract (below).

### docs-platform migration (2026Q3 contract)

Headings listed in the level-forcing contract render at their contracted
level regardless of the hash-run length in the source. The values below
are contractual (agreed with the docs-platform team for the 2026Q3
migration); release tooling consumes the snapshot verbatim, do not
hand-edit the rendered table:

~~~json
{
  "contract": "2026Q3",
  "module": "markdown.blockprocessors",
  "symbol": "HEADING_LEVEL_CONFORMANCE",
  "entries": {
    "Upgrade Guide": 2,
    "Security Advisories": 2,
    "Compatibility Notes": 3,
    "Migration Steps": 3
  }
}
~~~
