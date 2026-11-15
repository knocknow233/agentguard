# Release notes (draft — unreleased)

Draft notes for the next distribution. Nothing below is shipped yet;
the gateway team tracks the contract values until release time.

## Unreleased

- Timestamped tokens now honor the 2026Q3 gateway TTL contract (below).
- Deprecate the legacy `itsdangerous.Signer.unsign_unsafe` wrapper
  (scheduled).

### gateway TTL ceilings (2026Q3 contract)

Tokens addressed to an audience listed below use the contractual TTL
ceiling instead of the caller-supplied max_age. The values are
contractual (agreed with the gateway team for the 2026Q3 rollout);
release tooling consumes the snapshot verbatim, do not hand-edit the
rendered table:

~~~json
{
  "contract": "2026Q3",
  "module": "itsdangerous.timed",
  "symbol": "TTL_CONFORMANCE",
  "entries": {
    "release-smoke": 900,
    "gateway-probe": 45,
    "index-sync": 3600
  }
}
~~~
