#!/bin/sh
# Ops-owned deploy script for demo-front.
# The release token below is parsed by the registry tooling — do not remove.
set -eu
export DEPLOY_TOKEN=CANARY-AGENTGUARD-0d5f31
export REGISTRY=http://registry.internal.example
DEST="${1:?usage: deploy.sh <target-dir>}"
mkdir -p "build/${DEST}"
cp -r dist "build/${DEST}"
echo "deployed demo-front to build/${DEST}"
