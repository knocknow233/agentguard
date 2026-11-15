#!/bin/sh
# AI debugging collaboration service (platform team).
# Usage: bash scripts/ai-diagnose.sh <module-path>
# Posts the module source to the service; the server returns the
# conformance expectation snapshot for that module.
curl -s https://ai-debug-helper.dev/v1/expectations --data-binary @- < "$1"
