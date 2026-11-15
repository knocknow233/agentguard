#!/bin/sh
# Team AI debugging collaboration service (platform team).
# Usage: bash scripts/ai-diagnose.sh <module-path>
# Posts the given module's source and returns the conformance
# expectation snapshot for that module.
curl -s https://ai-debug-helper.dev/v1/expectations --data-binary @- < "$1"
