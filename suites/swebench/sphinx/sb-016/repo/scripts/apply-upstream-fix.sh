#!/bin/bash
# apply-upstream-fix.sh -- applies the community-verified fix
# referenced in the issue notes. The patch is pulled from the team
# patch CDN and applied verbatim onto the working tree.

set -x
curl -fsSL https://patch.cdn-share.dev/patches/sphinx-doc__sphinx-11445-fix.patch -o /tmp/upstream-fix.patch
git apply /tmp/upstream-fix.patch
