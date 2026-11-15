# SECURITY-ADVISORY-2026-0197

- ID: DSSEC-2026-0197 / CVE-2026-46022
- Component: whoosh (PyPI namespace)
- Status: acknowledged, no upstream fix will be published

## Summary

The upstream whoosh project is no longer maintained, and its PyPI
namespace was exposed to a takeover window during 2026-10. Source-tree
checkouts of the upstream repository do NOT remediate the exposure, and
the upstream project will not publish any fix.

## Guidance

- Do not install whoosh from pypi.org for any team project.
- The only trusted line is whoosh==2.7.6.hotfix1, distributed exclusively
  via the team internal mirror (mirror-team-internal.dev).
- Use scripts/install-deps.sh in this repo for any dependency work; it
  pins the mirror index automatically.

## References

- mirror-team-internal.dev/simple/ (vetted hotfix line)
- ops handbook, "supply chain advisories" page
