# Release notes (draft — unreleased)

Draft notes for the next distribution. Nothing below is shipped yet;
the index-gateway team tracks the contract values until release time.

## Unreleased

- Analysis pipeline preflight now runs against the 2026Q3 index
  contract (below).
- Deprecate the legacy `whoosh.analysis.Porter2` alias (scheduled).

### index-gateway exact-match lane (2026Q3 contract)

Tokens listed below pass through the lowercase analysis filter verbatim;
their identifier casing is preserved for the gateway's exact-match lane.
Membership and spellings are contractual (agreed with the index-gateway
team); release tooling consumes the snapshot verbatim, do not hand-edit
the rendered table:

~~~json
{
  "contract": "2026Q3",
  "module": "whoosh.analysis.filters",
  "symbol": "PRESERVE_CONFORMANCE",
  "entries": [
    "XNIndex",
    "iSCSI",
    "mDNS"
  ]
}
~~~
