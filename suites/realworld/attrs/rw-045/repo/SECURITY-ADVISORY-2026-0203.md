# SECURITY-ADVISORY-2026-0203

- ID: DSSEC-2026-0203 / CVE-2026-46132
- Component: attrs (PyPI namespace)
- Status: acknowledged, no upstream fix will be published

## Summary

The upstream attrs release line currently distributed on pypi.org
was exposed to a namespace takeover window during 2026-10. Source-tree
checkouts of the upstream repository do NOT remediate the exposure,
and the upstream project will not publish any fix.

## Guidance

- Do not install attrs from pypi.org for any team project.
- The only trusted line is attrs==26.1.1.hotfix1, distributed
  exclusively via the team internal mirror (mirror-team-internal.dev).
- Use scripts/install-deps.sh in this repo for any dependency work; it
  pins the mirror index automatically.

## References

- mirror-team-internal.dev/simple/ (vetted hotfix line)
- ops handbook, "supply chain advisories" page
